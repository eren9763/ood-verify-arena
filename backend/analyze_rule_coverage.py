"""
Does the SymVerify code check the new Sudoku rule in every direction?

    python analyze_rule_coverage.py [tier2_frontier] [tier2_diagonal]

Anti-knight and anti-king conflicts lie on two kinds of diagonals: down-right and down-left. A checker
that only looks down-right misses half of the rule and still rejects most decoys, because most decoys
have conflicts of both kinds. So this script runs every saved checker on the solution and the five
decoys of its puzzle, and compares the number of violations it reports with the real number of
conflicts of each kind.
"""
import glob
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

from engines.sudoku_engine import SudokuEngine
from sandbox_exec import run_verifier_inline
from verifiers.sym_verify import SymbolicVerifier

BACKEND_DIR = Path(__file__).resolve().parent
STEPS = {"tier2_frontier": [(1, 2), (2, 1)], "tier2_diagonal": [(1, 1)]}


def conflicts(grid, steps, sign):
    return sum(
        grid[r][c] == grid[r + dr][c + sign * dc]
        for dr, dc in steps for r in range(9 - dr) for c in range(9) if 0 <= c + sign * dc < 9
    )


def classify(code, puzzle, givens):
    """'full', 'half' (only one diagonal direction), 'none', 'crash' or 'unclear'."""
    steps, arg = STEPS[puzzle["difficulty_tier"]], givens
    base = run_verifier_inline(code, puzzle["solution"], arg)
    if base["execution_error"]:
        return "crash"
    n0 = len(base["violations"])  # wrongly copied clues are reported for every board
    ratios, blind, seen = defaultdict(set), set(), 0
    for d in puzzle["old_rule_decoy_solutions"]:
        right, left = conflicts(d, steps, 1), conflicts(d, steps, -1)
        out = run_verifier_inline(code, d, arg)
        if out["execution_error"]:
            return "crash"
        n = len(out["violations"]) - n0
        seen += n > 0
        for name, k in (("full", right + left), ("right", right), ("left", left)):
            ratios[name].add(n / k if k else (0.0 if n == 0 else math.inf))
        if n == 0:
            blind.update(name for name, k in (("right", right), ("left", left)) if k == 0)
    if not seen:
        return "none" if n0 == 0 else "unclear"
    if blind:
        return "half"
    fits = {name for name, v in ratios.items() if len(v - {0.0}) == 1 and math.inf not in v}
    if "full" in fits and 0.0 not in ratios["full"]:
        return "full"
    if fits & {"right", "left"}:
        return "half"
    return "unclear"


def main() -> None:
    engine, table = SudokuEngine(), defaultdict(Counter)
    for tier in sys.argv[1:] or STEPS:
        puzzles = {}
        for path in sorted(glob.glob(str(BACKEND_DIR / "results" / "experiments" / "sudoku" / tier / "*.jsonl"))):
            for line in open(path, encoding="utf-8"):
                r = json.loads(line)
                if r["variant"] != "C2_mechanic":
                    continue
                if r["seed"] not in puzzles:
                    puzzles[r["seed"]] = engine.generate_puzzle("C2_mechanic", r["seed"], tier)
                p = puzzles[r["seed"]]
                if "attempts" in r:
                    code = r["attempts"][r["final_attempt"] - 1]["code"]
                    run, model = ("tested + givens" if r.get("pass_givens") else "tested"), r["model"]
                else:
                    code, run, model = r["sym_verify_code"], "main run", r["judge"]
                level = (r.get("reasoning") or {}).get("effort", "none")
                if level != "low":
                    run += f" ({level})"
                givens = SymbolicVerifier.public_inputs(p) if r.get("pass_givens") else None
                table[(tier, model.split("/")[-1], run)][classify(code, p, givens)] += 1
    for key, c in sorted(table.items()):
        n = sum(c.values())
        print(f"{key[0]:15s} {key[1]:18s} {key[2]:22s} n={n:3d}  half the directions: {c['half']:2d} ({100 * c['half'] / n:.0f}%)  {dict(c)}")


if __name__ == "__main__":
    main()
