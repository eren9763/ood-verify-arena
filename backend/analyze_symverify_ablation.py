"""
Summarizes Ablation 4 (raw vs unit-test-filtered SymVerify) from run_symverify_ablation.py output.

    python analyze_symverify_ablation.py "results/experiments/*/*/symverify_*.jsonl"

Per file and variant, for the raw and the filtered verifier:
  acc_valid   share of correct candidates the verifier accepts
  rej_decoy   share of old-rule decoys it rejects
  rej_error   share of near-miss errors it rejects
  exec_err    share of candidates where the code crashed (counted as a rejection)
  perfect     share of puzzles where all candidates are classified correctly
  best_of_n   share of puzzles where the first accepted candidate is correct
plus how often the code was rewritten and how often the unit tests passed in the end.
"""
import argparse
import csv
import glob
import json
from collections import defaultdict
from typing import Any, Dict, List


def _rate(num: int, den: int) -> float:
    return num / den if den else float("nan")


def summarize(recs: List[Dict[str, Any]], key: str) -> Dict[str, float]:
    valid = decoy = error = 0
    acc_valid = rej_decoy = rej_error = crashed = total = perfect = best = 0
    for r in recs:
        cands = r["candidates"]
        ok_all = True
        first = next((c for c in cands if c[key]["passed"]), None)
        best += bool(first and first["is_valid_new_rule"])
        for c in cands:
            passed = c[key]["passed"]
            total += 1
            crashed += c[key]["execution_error"] is not None
            ok_all &= passed == c["is_valid_new_rule"]
            if c["is_valid_new_rule"]:
                valid += 1
                acc_valid += passed
            elif c["is_old_rule_decoy"]:
                decoy += 1
                rej_decoy += not passed
            else:
                error += 1
                rej_error += not passed
        perfect += ok_all
    n = len(recs)
    return {
        "acc_valid": _rate(acc_valid, valid),
        "rej_decoy": _rate(rej_decoy, decoy),
        "rej_error": _rate(rej_error, error),
        "exec_err": _rate(crashed, total),
        "perfect": _rate(perfect, n),
        "best_of_n": _rate(best, n),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("pattern", nargs="+")
    p.add_argument("--csv", default=None)
    args = p.parse_args()

    groups: Dict[tuple, List[Dict[str, Any]]] = defaultdict(list)
    for pat in args.pattern:
        for path in sorted(glob.glob(pat)):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        r = json.loads(line)
                        groups[(r["game"], r["difficulty_tier"], r["model"], bool(r.get("pass_givens")), r["variant"])].append(r)

    rows = []
    for (game, tier, model, givens, variant), recs in sorted(groups.items()):
        row = {"game": game, "tier": tier, "model": model, "pass_givens": givens, "variant": variant, "n": len(recs),
               "rewritten": _rate(sum(r["n_attempts"] > 1 for r in recs), len(recs)),
               "tests_passed": _rate(sum(r["tests_passed"] for r in recs), len(recs))}
        for key in ("raw", "final"):
            for k, v in summarize(recs, key).items():
                row[f"{key}_{k}"] = v
        rows.append(row)
        print(f"{game}/{tier} {model.split('/')[-1]}{' +givens' if givens else ''} {variant} n={len(recs)} "
              f"rewritten={row['rewritten']:.2f} tests_passed={row['tests_passed']:.2f}")
        for key in ("raw", "final"):
            print("   ", key.ljust(5), " ".join(f"{k}={row[f'{key}_{k}']:.3f}" for k in
                                             ("acc_valid", "rej_decoy", "rej_error", "exec_err", "perfect", "best_of_n")))
    if args.csv and rows:
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()
