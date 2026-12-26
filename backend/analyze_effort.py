"""
Does more thinking help the judge? Compares reasoning effort "low" and "high" on the 9x9 anti-knight
puzzles: the same 40 puzzles and the same 8 candidates per puzzle.

    python analyze_effort.py

The p-value is a paired sign-flip test over puzzles (10,000 resamples), because the four decoys of one
puzzle are not independent.
"""
import json
import random
from pathlib import Path

from verifiers.evaluator import NEURAL_ACCEPT_THRESHOLD

RUNS = Path(__file__).resolve().parent / "results" / "experiments" / "sudoku" / "tier2_frontier"


def load(path):
    recs = map(json.loads, path.open(encoding="utf-8"))
    return {r["seed"]: r for r in recs if r["variant"] == "C2_mechanic"}


def kind(cand):
    gt = cand["ground_truth"]
    return "correct" if gt["is_valid_new_rule"] else "decoy" if gt["is_old_rule_decoy"] else "near-miss"


def accepted(cands, who, k):
    if who == "judge":
        return [c["neural_judge"]["cot_score"] >= NEURAL_ACCEPT_THRESHOLD for c in cands if kind(c) == k]
    return [c["sym_verify"]["passed"] for c in cands if kind(c) == k]


def sign_flip_p(diffs, n=10_000):
    rng, observed = random.Random(0), abs(sum(diffs))
    return sum(abs(sum(d if rng.random() < 0.5 else -d for d in diffs)) >= observed for _ in range(n)) / n


def main():
    for high_path in sorted(RUNS.glob("pool2_high__*.jsonl")):
        low, high = load(RUNS / high_path.name.replace("_high", "")), load(high_path)
        assert low.keys() == high.keys()
        for s in low:
            assert [c["solution"] for c in low[s]["candidates"]] == [c["solution"] for c in high[s]["candidates"]]
        print(f"\n{high_path.stem.split('__')[1]} ({len(low)} puzzles)")
        for who in ("judge", "SymVerify"):
            for k in ("decoy", "correct", "near-miss"):
                a = {s: accepted(low[s]["candidates"], who, k) for s in low}
                b = {s: accepted(high[s]["candidates"], who, k) for s in low}
                n = sum(map(len, a.values()))
                p = sign_flip_p([sum(b[s]) - sum(a[s]) for s in low])
                print(f"  {who:9s} accepts {k:9s} low {sum(map(sum, a.values())):3d}/{n}"
                      f"  high {sum(map(sum, b.values())):3d}/{n}  p={p:.4f}")


if __name__ == "__main__":
    main()
