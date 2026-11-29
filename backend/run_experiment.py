"""
Runs a live experiment and saves every candidate to a JSONL file (one line per puzzle).

API keys are read from environment variables: OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY,
DEEPSEEK_API_KEY, OPENROUTER_API_KEY (provider "opensource").

Example (Qwen2.5-7B through OpenRouter, self-verification, Sudoku pilot):

    python run_experiment.py --game sudoku --seeds 0-19 \
        --solver-provider opensource --solver-model qwen/qwen-2.5-7b-instruct \
        --out results/experiments/sudoku_qwen7b_self.jsonl

Re-running the same command skips puzzles already in the output file, so an interrupted run
can be resumed. Compute metrics with analyze_results.py.
"""
import argparse
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from engines import BattleshipEngine, SudokuEngine, ZebraEngine
from schemas import ProviderConfig
from verifiers.evaluator import evaluate_candidate_pool
from verifiers.sym_verify import SymbolicVerifier

ENGINES = {"sudoku": SudokuEngine, "battleship": BattleshipEngine, "zebra": ZebraEngine}
ALL_VARIANTS = ["A_standard", "B_ic", "C1_isomorphic", "C2_mechanic"]
PROVIDERS = ["openai", "anthropic", "gemini", "deepseek", "opensource"]


def parse_seeds(text: str) -> List[int]:
    seeds: List[int] = []
    for part in text.split(","):
        part = part.strip()
        if "-" in part:
            lo, hi = part.split("-")
            seeds.extend(range(int(lo), int(hi) + 1))
        elif part:
            seeds.append(int(part))
    return seeds


def done_keys(out_path: Path) -> Set[Tuple[str, str, str, int]]:
    keys: Set[Tuple[str, str, str, int]] = set()
    if not out_path.exists():
        return keys
    with out_path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            keys.add((rec["game"], rec["variant"], rec["difficulty_tier"], int(rec["seed"])))
    return keys


def run_one(args: argparse.Namespace, cfg: ProviderConfig, variant: str, seed: int) -> Dict[str, Any]:
    engine = ENGINES[args.game]()
    puzzle_state = engine.generate_puzzle(variant=variant, seed=seed, difficulty_tier=args.tier)
    t0 = time.perf_counter()
    ev = evaluate_candidate_pool(engine=engine, puzzle_state=puzzle_state, mode="live", provider_config=cfg)

    # Analysis only: how often the LLM-written verifier is itself wrong (formalization error).
    diagnostics = None
    if ev["sym_verify_source"].startswith("llm_autoformalized"):
        diagnostics = SymbolicVerifier(provider="simulated").diagnose_verifier(
            ev["sym_verify_code"], puzzle_state
        )

    candidates = ev["candidates"]
    for c in candidates:
        c.pop("raw_solver_prompt", None)  # identical for every candidate; stored once below

    return {
        "run_name": args.run_name or Path(args.out).stem,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "game": args.game,
        "variant": variant,
        "difficulty_tier": args.tier,
        "seed": seed,
        "solver": f"{cfg.solver_provider}/{cfg.solver_model}",
        "judge": f"{cfg.judge_provider or cfg.solver_provider}/{cfg.judge_model or cfg.solver_model}",
        "verification_type": "self" if cfg.use_same_as_judge else "cross",
        "num_candidates": cfg.num_candidates,
        "temperature": cfg.temperature,
        "elapsed_s": round(time.perf_counter() - t0, 1),
        "raw_solver_prompt": ev["raw_solver_prompt"],
        "leakage_check_passed": ev["leakage_check_passed"],
        "metrics": ev["metrics"],
        "sym_verify_source": ev["sym_verify_source"],
        "sym_verify_code": ev["sym_verify_code"],
        "sym_verify_diagnostics": diagnostics,
        "candidates": candidates,
        "puzzle_state": puzzle_state,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--game", choices=list(ENGINES), default="sudoku")
    p.add_argument("--variants", default=",".join(ALL_VARIANTS), help="Comma-separated variants")
    p.add_argument("--tier", choices=["tier1_standard", "tier2_frontier"], default="tier1_standard")
    p.add_argument("--seeds", default="0-19", help="e.g. 0-19 or 0,3,5")
    p.add_argument("--solver-provider", choices=PROVIDERS, required=True)
    p.add_argument("--solver-model", required=True)
    p.add_argument("--solver-base-url", default=None)
    p.add_argument("--judge-provider", choices=PROVIDERS, default=None, help="Omit for self-verification")
    p.add_argument("--judge-model", default=None)
    p.add_argument("--judge-base-url", default=None)
    p.add_argument("--n", type=int, default=8, help="Candidates per puzzle")
    p.add_argument("--temperature", type=float, default=0.7)
    p.add_argument("--workers", type=int, default=4, help="Puzzles evaluated in parallel")
    p.add_argument("--out", required=True, help="Output .jsonl path")
    p.add_argument("--run-name", default=None)
    args = p.parse_args()

    cross = args.judge_provider is not None or args.judge_model is not None
    cfg = ProviderConfig(
        solver_provider=args.solver_provider,
        solver_model=args.solver_model,
        solver_base_url=args.solver_base_url,
        use_same_as_judge=not cross,
        judge_provider=args.judge_provider or args.solver_provider,
        judge_model=args.judge_model or args.solver_model,
        judge_base_url=args.judge_base_url,
        num_candidates=args.n,
        temperature=args.temperature,
    )

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    finished = done_keys(out_path)
    jobs = [
        (v, s)
        for v in [v.strip() for v in args.variants.split(",") if v.strip()]
        for s in parse_seeds(args.seeds)
        if (args.game, v, args.tier, s) not in finished
    ]
    print(f"{len(jobs)} puzzles to run ({len(finished)} already in {out_path})")

    lock = threading.Lock()
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {pool.submit(run_one, args, cfg, v, s): (v, s) for v, s in jobs}
        for i, fut in enumerate(as_completed(futures), start=1):
            v, s = futures[fut]
            try:
                rec = fut.result()
            except Exception as exc:  # keep going; the puzzle is retried on the next run
                print(f"[{i}/{len(jobs)}] {v} seed={s} FAILED: {type(exc).__name__}: {exc}")
                continue
            with lock, out_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            m = rec["metrics"]
            print(
                f"[{i}/{len(jobs)}] {v} seed={s} gen_acc={m['generation_accuracy']:.2f} "
                f"neural_gap={m['neural_gv_gap']:+.2f} sym_gap={m['sym_gv_gap']:+.2f} "
                f"solver_err={m['solver_error_count']} judge_err={m['judge_error_count']} "
                f"({rec['elapsed_s']}s)"
            )


if __name__ == "__main__":
    main()
