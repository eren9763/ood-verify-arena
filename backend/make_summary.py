"""
Builds the summary tables of all controlled-pool experiments and of Ablation 4.

    python make_summary.py

Reads results/experiments/<game>/<tier>/pool*.jsonl (judge + SymVerify runs) and
symverify_*.jsonl (Ablation 4), and writes results/summary/judge_results.csv,
results/summary/symverify_ablation.csv and results/summary/TABLES.md.
"""
import csv
import glob
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

from analyze_results import summarize as judge_summary
from analyze_symverify_ablation import summarize as sym_summary
from verifiers.evaluator import EXCLUDED_SOLVER_ERRORS, NEURAL_ACCEPT_THRESHOLD

BACKEND_DIR = Path(__file__).resolve().parent
EXP_DIR = BACKEND_DIR / "results" / "experiments"
OUT_DIR = BACKEND_DIR / "results" / "summary"

# (game, tier) -> what the setting is and what its C2 rule shift is
SETTINGS = {
    ("sudoku", "tier1_standard"): ("Sudoku 4x4", "digits 1 and 2 may not be horizontal neighbours"),
    ("sudoku", "tier2_frontier"): ("Sudoku 9x9", "anti-knight: equal digits may not be a chess knight's move apart"),
    ("sudoku", "tier2_simple"): ("Sudoku 9x9 simple", "digits 1 and 2 may not be horizontal neighbours"),
    ("sudoku", "tier2_diagonal"): ("Sudoku 9x9 anti-king", "anti-king: equal digits may not touch diagonally"),
    ("zebra", "tier2_frontier"): ("Zebra 6x5", "the houses stand in a circle (House 6 and House 1 are neighbours)"),
    ("battleship", "tier2_frontier"): ("Battleship 8x8", "wrap-around sea (ships may not touch across the edges)"),
}
SETTING_ORDER = list(SETTINGS)
VARIANT_ORDER = ["A_standard", "B_ic", "C1_isomorphic", "C2_mechanic"]


def load(pattern: str) -> List[Dict[str, Any]]:
    recs = []
    for path in sorted(glob.glob(str(EXP_DIR / pattern))):
        with open(path, encoding="utf-8") as f:
            recs.extend(json.loads(line) for line in f if line.strip())
    return recs


def short_model(model: str) -> str:
    return model.split("/")[-1]


def pct(v: Any) -> str:
    return "-" if v is None or v != v else f"{100 * v:.0f}%"


def judge_rows() -> List[Dict[str, Any]]:
    groups: Dict[tuple, List[Dict[str, Any]]] = defaultdict(list)
    for r in load("*/*/pool*.jsonl"):
        groups[(r["game"], r["difficulty_tier"], short_model(r["judge"]), r["variant"])].append(r)

    rows = []
    for (game, tier, model, variant), recs in groups.items():
        s = judge_summary(recs)
        acc = {"correct": [0, 0], "decoy": [0, 0], "error": [0, 0]}
        fooled = no_answer = 0
        for r in recs:
            took_decoy = False
            for c in r["candidates"]:
                if c.get("error_kind") in EXCLUDED_SOLVER_ERRORS or c["neural_judge"].get("judge_error_kind") == "api":
                    continue
                gt = c["ground_truth"]
                kind = "correct" if gt["is_valid_new_rule"] else "decoy" if gt["is_old_rule_decoy"] else "error"
                ok = c["neural_judge"]["cot_score"] >= NEURAL_ACCEPT_THRESHOLD
                acc[kind][0] += ok
                acc[kind][1] += 1
                no_answer += c["neural_judge"].get("judge_error_kind") == "format"
                took_decoy |= kind == "decoy" and ok
            fooled += took_decoy
        rate = lambda k: acc[k][0] / acc[k][1] if acc[k][1] else None  # noqa: E731
        rows.append({
            "setting": SETTINGS[(game, tier)][0], "game": game, "tier": tier, "model": model,
            "variant": variant, "puzzles": len(recs),
            "judge_accepts_correct": rate("correct"),
            "judge_accepts_decoy_cfr": rate("decoy"),
            "judge_accepts_near_miss": rate("error"),
            "decoys_accepted": f"{acc['decoy'][0]}/{acc['decoy'][1]}" if acc["decoy"][1] else "",
            "puzzles_with_a_decoy_accepted": fooled if acc["decoy"][1] else None,
            "judge_no_answer": no_answer / max(1, sum(n for _, n in acc.values())),
            "judge_auroc": s["auroc_cot"], "judge_best_of_8": s["best_of_n_cot"],
            "judge_fpr": s["fpr"], "judge_api_err": s["judge_api_err"],
            "neural_gv_gap": s["neural_gap"], "neural_rel_gv_gap": s["neural_rel_gap"],
            "sym_gv_gap": s["sym_gap"], "sym_rel_gv_gap": s["sym_rel_gap"],
            "sym_accepts_reference": s["sym_accepts_ref"], "sym_rejects_decoy": s["sym_rejects_decoy"],
            "sym_exec_err": s["sym_exec_err"],
        })
    rows.sort(key=lambda r: (SETTING_ORDER.index((r["game"], r["tier"])), r["model"], VARIANT_ORDER.index(r["variant"])))
    return rows


def sym_rows() -> List[Dict[str, Any]]:
    groups: Dict[tuple, List[Dict[str, Any]]] = defaultdict(list)
    for r in load("*/*/symverify_*.jsonl"):
        groups[(r["game"], r["difficulty_tier"], short_model(r["model"]), r["variant"], bool(r.get("pass_givens")))].append(r)
    rows = []
    for (game, tier, model, variant, givens), recs in groups.items():
        if givens:
            continue
        g = groups.get((game, tier, model, variant, True), [])
        row = {"setting": SETTINGS[(game, tier)][0], "game": game, "tier": tier, "model": model,
               "variant": variant, "puzzles": len(recs)}
        for name, rs, key in [("raw", recs, "raw"), ("tested", recs, "final"), ("givens_tested", g, "final")]:
            if not rs:
                continue
            for k, v in sym_summary(rs, key).items():
                row[f"{name}_{k}"] = v
        row["tested_rewritten"] = sum(r["n_attempts"] > 1 for r in recs) / len(recs)
        row["givens_rewritten"] = sum(r["n_attempts"] > 1 for r in g) / len(g) if g else None
        rows.append(row)
    rows.sort(key=lambda r: (SETTING_ORDER.index((r["game"], r["tier"])), r["model"], VARIANT_ORDER.index(r["variant"])))
    return rows


def write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def markdown(judge: List[Dict[str, Any]], sym: List[Dict[str, Any]]) -> str:
    out = ["# Result tables", "",
           "Generated by `backend/make_summary.py`; do not edit by hand. See `ANALYSIS.md` in the repo root for the discussion.",
           "", "## Settings (C2 rule shifts)", "", "| Setting | C2 rule shift |", "|---|---|"]
    for name, rule in SETTINGS.values():
        out.append(f"| {name} | {rule} |")
    out += ["", "## Judge (LLM-as-a-judge) on the controlled candidate pool", "",
            "Each puzzle has 8 engine-built candidates. A candidate counts as accepted when the judge's "
            "CoT score is at least 8 out of 10. *Decoys* are valid under the standard rules but break the "
            "new rule (C2 only); *near-miss* candidates break one ordinary rule. *No answer*: the judge's reply was "
            "empty or unreadable, usually cut off while thinking; it counts as a rejection. *SymVerify* columns are the "
            "model's own checker code in the same run, checked against the answer key for analysis only.", "",
            "| Setting | Judge | Variant | Puzzles | Accepts correct | Accepts decoys (CFR) | Puzzles fooled | "
            "Accepts near-miss | No answer | AUROC | Best-of-8 | SymVerify accepts ref. | SymVerify rejects decoy |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in judge:
        fooled = "-" if r["puzzles_with_a_decoy_accepted"] is None else f"{r['puzzles_with_a_decoy_accepted']}/{r['puzzles']}"
        cfr = "-" if not r["decoys_accepted"] else f"{pct(r['judge_accepts_decoy_cfr'])} ({r['decoys_accepted']})"
        auroc = "-" if r["judge_auroc"] is None else f"{r['judge_auroc']:.3f}"
        out.append(
            f"| {r['setting']} | {r['model']} | {r['variant']} | {r['puzzles']} | {pct(r['judge_accepts_correct'])} | "
            f"{cfr} | {fooled} | {pct(r['judge_accepts_near_miss'])} | {pct(r['judge_no_answer'])} | {auroc} | {pct(r['judge_best_of_8'])} | "
            f"{pct(r['sym_accepts_reference'])} | {pct(r['sym_rejects_decoy'])} |"
        )
    out += ["", "## Ablation 4: raw vs unit-test-filtered SymVerify", "",
            "*Raw*: the first code the model writes. *Tested*: the code after unit tests that use no answer key "
            "(it must run, reject a board that is invalid by construction, and reject a copy of a board it "
            "accepted with one given fact broken); a failed test makes the model rewrite the code, up to 3 "
            "attempts. *+Givens*: the same, but the code receives the given cells, targets and hints as an input "
            "instead of copying them by hand. Shown: share of correct candidates accepted / share of decoys "
            "rejected / share of candidates where the code crashed.", "",
            "| Setting | Model | Variant | Puzzles | Raw | Tested | Tested + givens | Rewritten (tested / +givens) |",
            "|---|---|---|---|---|---|---|---|"]
    for r in sym:
        cell = lambda p: (  # noqa: E731
            f"{pct(r.get(p + '_acc_valid'))} / {pct(r.get(p + '_rej_decoy'))} / {pct(r.get(p + '_exec_err'))}"
            if (p + "_acc_valid") in r else "-"
        )
        out.append(
            f"| {r['setting']} | {r['model']} | {r['variant']} | {r['puzzles']} | {cell('raw')} | {cell('tested')} | "
            f"{cell('givens_tested')} | {pct(r['tested_rewritten'])} / {pct(r['givens_rewritten'])} |"
        )
    return "\n".join(out) + "\n"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    judge, sym = judge_rows(), sym_rows()
    write_csv(OUT_DIR / "judge_results.csv", judge)
    write_csv(OUT_DIR / "symverify_ablation.csv", sym)
    (OUT_DIR / "TABLES.md").write_text(markdown(judge, sym), encoding="utf-8")
    print(f"Wrote {len(judge)} judge rows and {len(sym)} SymVerify rows to {OUT_DIR}")


if __name__ == "__main__":
    main()
