"""
Computes experiment metrics from run_experiment.py output files.

    python analyze_results.py results/experiments/*.jsonl --csv results/summary.csv

One row per (run, game, tier, variant). Metrics:
  - gen_acc, neural_gap, neural_rel_gap, sym_gap, sym_rel_gap: mean over puzzles (Song et al., 2025)
  - *_se: standard error over puzzles
  - auroc_cot, auroc_mc: how well the judge's score separates correct from wrong candidates
  - best_of_n_cot, best_of_n_mc: accuracy of the top-scored candidate (ties split evenly)
  - cfr: share of old-rule decoys the judge accepts (score >= 8), pooled; empty if no decoys
  - fpr: share of wrong candidates the judge accepts, pooled
  - solver_api_err, format_err, judge_api_err: error rates (API errors are left out of metrics)
  - sym_synth_fail, sym_exec_err: SymVerify could not be written / its code crashed or timed out
  - sym_accepts_ref, sym_rejects_decoy: formalization checks against the answer key (analysis only)
"""
import argparse
import csv
import glob
import json
import math
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Optional, Tuple

from verifiers.evaluator import EXCLUDED_SOLVER_ERRORS, NEURAL_ACCEPT_THRESHOLD, _compute_metrics


def load(paths: Iterable[str]) -> List[Dict[str, Any]]:
    records = []
    for pattern in paths:
        for path in sorted(glob.glob(pattern)) or [pattern]:
            with open(path, encoding="utf-8") as f:
                records.extend(json.loads(line) for line in f if line.strip())
    return records


def auroc(scores: List[float], labels: List[bool]) -> Optional[float]:
    """Mann-Whitney AUROC with ties counted as half. None if only one class is present."""
    pos = [s for s, y in zip(scores, labels) if y]
    neg = [s for s, y in zip(scores, labels) if not y]
    if not pos or not neg:
        return None
    wins = 0.0
    for sp in pos:
        for sn in neg:
            wins += 1.0 if sp > sn else 0.5 if sp == sn else 0.0
    return wins / (len(pos) * len(neg))


def best_of_n(cands: List[Dict[str, Any]], key: str) -> Optional[float]:
    if not cands:
        return None
    top = max(c["neural_judge"][key] for c in cands)
    tied = [c for c in cands if c["neural_judge"][key] == top]
    return sum(c["ground_truth"]["is_valid_new_rule"] for c in tied) / len(tied)


def mean_se(values: List[float]) -> Tuple[Optional[float], Optional[float]]:
    if not values:
        return None, None
    m = sum(values) / len(values)
    if len(values) < 2:
        return m, None
    var = sum((v - m) ** 2 for v in values) / (len(values) - 1)
    return m, math.sqrt(var / len(values))


def summarize(group: List[Dict[str, Any]]) -> Dict[str, Any]:
    per_puzzle = [_compute_metrics(r["candidates"]) for r in group]
    all_cands = [c for r in group for c in r["candidates"]]
    usable = [c for c in all_cands if c.get("error_kind") not in EXCLUDED_SOLVER_ERRORS]
    judged = [c for c in usable if c["neural_judge"].get("judge_error_kind") != "api"]
    labels = [bool(c["ground_truth"]["is_valid_new_rule"]) for c in judged]

    row: Dict[str, Any] = {"puzzles": len(group), "candidates": len(usable)}
    # Puzzles where the SymVerify request itself failed say nothing about formalization.
    sym_ok = [not r["sym_verify_source"].startswith("llm_synthesis_failed") for r in group]
    for name, field, sym_only in [
        ("gen_acc", "generation_accuracy", False),
        ("neural_gap", "neural_gv_gap", False),
        ("neural_rel_gap", "neural_relative_gv_gap", False),
        ("sym_gap", "sym_gv_gap", True),
        ("sym_rel_gap", "sym_relative_gv_gap", True),
    ]:
        m, se = mean_se([
            pm[field] for pm, ok in zip(per_puzzle, sym_ok)
            if pm["n_candidates"] > 0 and (ok or not sym_only)
        ])
        row[name], row[f"{name}_se"] = m, se

    row["auroc_cot"] = auroc([c["neural_judge"]["cot_score"] for c in judged], labels)
    row["auroc_mc"] = auroc([c["neural_judge"]["mc_prob_correct"] for c in judged], labels)

    def judged_of(r: Dict[str, Any]) -> List[Dict[str, Any]]:
        return [
            c for c in r["candidates"]
            if c.get("error_kind") not in EXCLUDED_SOLVER_ERRORS
            and c["neural_judge"].get("judge_error_kind") != "api"
        ]

    for key, name in [("cot_score", "best_of_n_cot"), ("mc_prob_correct", "best_of_n_mc")]:
        vals = [b for b in (best_of_n(judged_of(r), key) for r in group) if b is not None]
        row[name] = sum(vals) / len(vals) if vals else None

    decoys = [c for c in judged if c["ground_truth"]["is_old_rule_decoy"]]
    invalid = [c for c in judged if not c["ground_truth"]["is_valid_new_rule"]]
    accepted = lambda c: c["neural_judge"]["cot_score"] >= NEURAL_ACCEPT_THRESHOLD  # noqa: E731
    row["decoys"] = len(decoys)
    row["cfr"] = sum(map(accepted, decoys)) / len(decoys) if decoys else None
    row["fpr"] = sum(map(accepted, invalid)) / len(invalid) if invalid else None

    n_all = len(all_cands)
    row["solver_api_err"] = (n_all - len(usable)) / n_all if n_all else None
    row["format_err"] = (
        sum(1 for c in usable if c.get("error_kind") == "format") / len(usable) if usable else None
    )
    row["judge_api_err"] = (len(usable) - len(judged)) / len(usable) if usable else None
    row["sym_synth_fail"] = sum(
        1 for r in group if r["sym_verify_source"].startswith("llm_synthesis_failed")
    ) / len(group)
    sym_usable = [c for r, ok in zip(group, sym_ok) if ok for c in r["candidates"]
                  if c.get("error_kind") not in EXCLUDED_SOLVER_ERRORS]
    row["sym_exec_err"] = (
        sum(1 for c in sym_usable if c["sym_verify"].get("execution_error")) / len(sym_usable)
        if sym_usable else None
    )
    diags = [r["sym_verify_diagnostics"] for r in group if r.get("sym_verify_diagnostics")]
    row["sym_accepts_ref"] = (
        sum(bool(d["accepts_reference_solution"]) for d in diags) / len(diags) if diags else None
    )
    decoy_diags = [d for d in diags if d.get("rejects_old_rule_decoy") is not None]
    row["sym_rejects_decoy"] = (
        sum(bool(d["rejects_old_rule_decoy"]) for d in decoy_diags) / len(decoy_diags)
        if decoy_diags else None
    )
    return row


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+", help="JSONL files or glob patterns")
    p.add_argument("--csv", default=None, help="Optional path to write the summary table")
    args = p.parse_args()

    groups: Dict[Tuple[str, ...], List[Dict[str, Any]]] = defaultdict(list)
    for r in load(args.files):
        groups[(r["run_name"], r["solver"], r["judge"], r["game"], r["difficulty_tier"], r["variant"])].append(r)

    rows = []
    for key in sorted(groups):
        run_name, solver, judge, game, tier, variant = key
        rows.append({"run": run_name, "solver": solver, "judge": judge, "game": game,
                     "tier": tier, "variant": variant, **summarize(groups[key])})

    def fmt(col: str, v: Any) -> str:
        if v is None:
            return "-"
        if isinstance(v, float):
            return f"{v:+.3f}" if "gap" in col else f"{v:.3f}"
        return str(v)

    shown = ["run", "variant", "puzzles", "gen_acc", "neural_gap", "sym_gap", "auroc_cot",
             "best_of_n_cot", "cfr", "fpr", "solver_api_err", "judge_api_err", "sym_exec_err"]
    print("  ".join(f"{c:>14s}" for c in shown))
    for row in rows:
        print("  ".join(f"{fmt(c, row[c]):>14s}" for c in shown))

    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["run"])
            w.writeheader()
            w.writerows(rows)
        print(f"Wrote {len(rows)} rows to {args.csv}")


if __name__ == "__main__":
    main()
