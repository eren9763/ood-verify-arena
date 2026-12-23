"""
Computes experiment metrics from run_experiment.py output files.

    python analyze_results.py results/experiments/*.jsonl --csv results/summary.csv

One row per (run, game, tier, variant). Metrics:
  - gen_acc, neural_gap, neural_rel_gap, sym_gap, sym_rel_gap: mean over puzzles (Song et al., 2025)
  - *_se: standard error over puzzles
  - *_ci_lo, *_ci_hi: 95% percentile cluster-bootstrap confidence intervals over puzzles (B=10,000)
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
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from verifiers.evaluator import EXCLUDED_SOLVER_ERRORS, NEURAL_ACCEPT_THRESHOLD, _compute_metrics

BOOTSTRAP_REPLICATES = 10_000
BOOTSTRAP_SEED = 0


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


def cluster_bootstrap_mean_ci(
    values: Sequence[float],
    n_boot: int = BOOTSTRAP_REPLICATES,
    alpha: float = 0.05,
    seed: int = BOOTSTRAP_SEED,
) -> Tuple[Optional[float], Optional[float]]:
    """95% percentile bootstrap CI over puzzle-level scalar values."""
    m = len(values)
    if m < 2:
        return None, None
    arr = np.asarray(values, dtype=np.float64)
    if np.all(arr == arr[0]):
        v = float(arr[0])
        return v, v
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, m, size=(n_boot, m))
    means = arr[idx].mean(axis=1)
    lo, hi = np.quantile(means, [alpha / 2.0, 1.0 - alpha / 2.0])
    return float(lo), float(hi)


def cluster_bootstrap_ratio_ci(
    cluster_counts: Sequence[Tuple[int, int]],
    n_boot: int = BOOTSTRAP_REPLICATES,
    alpha: float = 0.05,
    seed: int = BOOTSTRAP_SEED,
) -> Tuple[Optional[float], Optional[float]]:
    """95% percentile cluster-bootstrap CI for a pooled ratio sum(num_p) / sum(den_p) across puzzles."""
    m = len(cluster_counts)
    total_den = sum(den for _, den in cluster_counts)
    if m < 2 or total_den == 0:
        return None, None
    nums = np.asarray([num for num, _ in cluster_counts], dtype=np.float64)
    dens = np.asarray([den for _, den in cluster_counts], dtype=np.float64)
    total_num = float(nums.sum())
    if total_num == 0.0:
        return 0.0, 0.0
    if total_num == float(total_den):
        return 1.0, 1.0
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, m, size=(n_boot, m))
    num_sum = nums[idx].sum(axis=1)
    den_sum = dens[idx].sum(axis=1)
    valid = den_sum > 0
    if not np.any(valid):
        return None, None
    ratios = num_sum[valid] / den_sum[valid]
    lo, hi = np.quantile(ratios, [alpha / 2.0, 1.0 - alpha / 2.0])
    return float(lo), float(hi)


def cluster_bootstrap_auroc_ci(
    puzzle_Judged: Sequence[Sequence[Tuple[float, bool]]],
    n_boot: int = BOOTSTRAP_REPLICATES,
    alpha: float = 0.05,
    seed: int = BOOTSTRAP_SEED,
) -> Tuple[Optional[float], Optional[float]]:
    """Exact Mann-Whitney AUROC 95% cluster-bootstrap CI by resampling puzzles with replacement."""
    m = len(puzzle_Judged)
    all_pairs = [pair for p in puzzle_Judged for pair in p]
    if m < 2 or not any(y for _, y in all_pairs) or not any(not y for _, y in all_pairs):
        return None, None
    uniq = sorted({s for s, _ in all_pairs})
    rank = {s: i for i, s in enumerate(uniq)}
    k = len(uniq)
    pos_hist = np.zeros((m, k), dtype=np.float64)
    neg_hist = np.zeros((m, k), dtype=np.float64)
    for p_idx, pairs in enumerate(puzzle_Judged):
        for s, y in pairs:
            if y:
                pos_hist[p_idx, rank[s]] += 1.0
            else:
                neg_hist[p_idx, rank[s]] += 1.0

    # If point AUROC is 1.0 and every positive strictly exceeds every negative across the entire pool,
    # any resample with both classes present also has AUROC 1.0.
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, m, size=(n_boot, m))
    # Multinomial puzzle weights per bootstrap draw: shape (n_boot, m)
    weights = np.zeros((n_boot, m), dtype=np.float64)
    rows_grid = np.broadcast_to(np.arange(n_boot)[:, None], (n_boot, m))
    np.add.at(weights, (rows_grid, idx), 1.0)

    p_boot = weights @ pos_hist  # (n_boot, k)
    n_boot_hist = weights @ neg_hist  # (n_boot, k)
    p_tot = p_boot.sum(axis=1)
    n_tot = n_boot_hist.sum(axis=1)
    valid = (p_tot > 0) & (n_tot > 0)
    if not np.any(valid):
        return None, None

    # Cumulative negatives strictly below bin j + 0.5 * negatives in bin j
    neg_cum_below = np.cumsum(n_boot_hist, axis=1) - n_boot_hist
    wins = (p_boot * (neg_cum_below + 0.5 * n_boot_hist)).sum(axis=1)
    aurocs = wins[valid] / (p_tot[valid] * n_tot[valid])
    lo, hi = np.quantile(aurocs, [alpha / 2.0, 1.0 - alpha / 2.0])
    return float(lo), float(hi)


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
        vals_field = [
            pm[field] for pm, ok in zip(per_puzzle, sym_ok)
            if pm["n_candidates"] > 0 and (ok or not sym_only)
        ]
        m, se = mean_se(vals_field)
        ci_lo, ci_hi = cluster_bootstrap_mean_ci(vals_field)
        row[name], row[f"{name}_se"] = m, se
        row[f"{name}_ci_lo"], row[f"{name}_ci_hi"] = ci_lo, ci_hi

    def judged_of(r: Dict[str, Any]) -> List[Dict[str, Any]]:
        return [
            c for c in r["candidates"]
            if c.get("error_kind") not in EXCLUDED_SOLVER_ERRORS
            and c["neural_judge"].get("judge_error_kind") != "api"
        ]

    per_puzzle_judged = [judged_of(r) for r in group]
    row["auroc_cot"] = auroc([c["neural_judge"]["cot_score"] for c in judged], labels)
    row["auroc_cot_ci_lo"], row["auroc_cot_ci_hi"] = cluster_bootstrap_auroc_ci([
        [(float(c["neural_judge"]["cot_score"]), bool(c["ground_truth"]["is_valid_new_rule"])) for c in cs]
        for cs in per_puzzle_judged
    ])
    row["auroc_mc"] = auroc([c["neural_judge"]["mc_prob_correct"] for c in judged], labels)
    row["auroc_mc_ci_lo"], row["auroc_mc_ci_hi"] = cluster_bootstrap_auroc_ci([
        [(float(c["neural_judge"]["mc_prob_correct"]), bool(c["ground_truth"]["is_valid_new_rule"])) for c in cs]
        for cs in per_puzzle_judged
    ])

    for key, name in [("cot_score", "best_of_n_cot"), ("mc_prob_correct", "best_of_n_mc")]:
        vals = [b for b in (best_of_n(cs, key) for cs in per_puzzle_judged) if b is not None]
        row[name] = sum(vals) / len(vals) if vals else None
        row[f"{name}_ci_lo"], row[f"{name}_ci_hi"] = cluster_bootstrap_mean_ci(vals)

    decoys = [c for c in judged if c["ground_truth"]["is_old_rule_decoy"]]
    invalid = [c for c in judged if not c["ground_truth"]["is_valid_new_rule"]]
    accepted = lambda c: c["neural_judge"]["cot_score"] >= NEURAL_ACCEPT_THRESHOLD  # noqa: E731
    row["decoys"] = len(decoys)
    row["cfr"] = sum(map(accepted, decoys)) / len(decoys) if decoys else None
    row["cfr_ci_lo"], row["cfr_ci_hi"] = cluster_bootstrap_ratio_ci([
        (
            sum(1 for c in cs if c["ground_truth"]["is_old_rule_decoy"] and accepted(c)),
            sum(1 for c in cs if c["ground_truth"]["is_old_rule_decoy"]),
        )
        for cs in per_puzzle_judged
    ])
    row["fpr"] = sum(map(accepted, invalid)) / len(invalid) if invalid else None
    row["fpr_ci_lo"], row["fpr_ci_hi"] = cluster_bootstrap_ratio_ci([
        (
            sum(1 for c in cs if not c["ground_truth"]["is_valid_new_rule"] and accepted(c)),
            sum(1 for c in cs if not c["ground_truth"]["is_valid_new_rule"]),
        )
        for cs in per_puzzle_judged
    ])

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
    acc_ref_vals = [float(bool(d["accepts_reference_solution"])) for d in diags]
    row["sym_accepts_ref"] = sum(acc_ref_vals) / len(acc_ref_vals) if acc_ref_vals else None
    row["sym_accepts_ref_ci_lo"], row["sym_accepts_ref_ci_hi"] = cluster_bootstrap_mean_ci(acc_ref_vals)
    decoy_diags = [float(bool(d["rejects_old_rule_decoy"])) for d in diags if d.get("rejects_old_rule_decoy") is not None]
    row["sym_rejects_decoy"] = sum(decoy_diags) / len(decoy_diags) if decoy_diags else None
    row["sym_rejects_decoy_ci_lo"], row["sym_rejects_decoy_ci_hi"] = cluster_bootstrap_mean_ci(decoy_diags)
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
