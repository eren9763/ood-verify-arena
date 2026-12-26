"""
Runs a live experiment and saves every candidate to a JSONL file (one line per puzzle).

API keys come from environment variables or from backend/.env (git-ignored): OPENAI_API_KEY,
ANTHROPIC_API_KEY, GEMINI_API_KEY, DEEPSEEK_API_KEY, OPENROUTER_API_KEY (provider "opensource").

Example (Qwen3.5-9B through OpenRouter, self-verification, Sudoku pilot):

    python run_experiment.py --game sudoku --seeds 0-19 \
        --solver-provider opensource --solver-model qwen/qwen3.5-9b

Each model gets its own file, by default
results/experiments/<game>/<tier>/<solver>[__judge-<judge>].jsonl (pool__<model> for
--candidates engine; a reasoning effort other than "low" is added to the name). Re-running the same command
skips puzzles already in that file, so an interrupted run can be resumed. Compute metrics with
analyze_results.py.
"""
import argparse
import json
import os
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from engines import BattleshipEngine, SudokuEngine, ZebraEngine
from schemas import ProviderConfig
from verifiers.evaluator import evaluate_candidate_pool
from verifiers.llm_router import PROVIDER_ENV_KEYS, MultiProviderLLMRouter
from verifiers.sym_verify import SymbolicVerifier

ENGINES = {"sudoku": SudokuEngine, "battleship": BattleshipEngine, "zebra": ZebraEngine}
ALL_VARIANTS = ["A_standard", "B_ic", "C1_isomorphic", "C2_mechanic"]
PROVIDERS = ["openai", "anthropic", "gemini", "deepseek", "opensource"]
BACKEND_DIR = Path(__file__).resolve().parent


def load_env_file(path: Path) -> None:
    """Sets KEY=VALUE lines from a .env file as environment variables. Existing variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value


def slug(model: str) -> str:
    return model.replace("/", "_").replace(":", "-")


def openrouter_key_usage() -> Optional[float]:
    """Total USD spent so far with the OpenRouter key, or None if it cannot be read."""
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        return None
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/key", headers={"Authorization": f"Bearer {key}"}
    )
    for attempt in range(3):  # the endpoint sometimes fails briefly when several runs start at once
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return float(json.load(resp)["data"]["usage"])
        except Exception:
            time.sleep(2 * (attempt + 1))
    return None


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
            if rec.get("reasoning") != MultiProviderLLMRouter.openrouter_reasoning:
                raise SystemExit(f"{out_path} holds runs with reasoning {rec.get('reasoning')}. Use another --out.")
            keys.add((rec["game"], rec["variant"], rec["difficulty_tier"], int(rec["seed"])))
    return keys


def run_one(args: argparse.Namespace, cfg: ProviderConfig, variant: str, seed: int) -> Dict[str, Any]:
    engine = ENGINES[args.game]()
    puzzle_state = engine.generate_puzzle(variant=variant, seed=seed, difficulty_tier=args.tier)
    t0 = time.perf_counter()
    ev = evaluate_candidate_pool(
        engine=engine, puzzle_state=puzzle_state, mode="live", provider_config=cfg,
        candidate_source=args.candidates,
    )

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
        "solver": "engine-pool" if args.candidates == "engine" else f"{cfg.solver_provider}/{cfg.solver_model}",
        "judge": f"{cfg.judge_provider or cfg.solver_provider}/{cfg.judge_model or cfg.solver_model}",
        "candidate_source": args.candidates,
        "verification_type": (
            "controlled-pool" if args.candidates == "engine"
            else "self" if cfg.use_same_as_judge else "cross"
        ),
        "num_candidates": cfg.num_candidates,
        "temperature": cfg.temperature,
        "reasoning": MultiProviderLLMRouter.openrouter_reasoning,
        "min_max_tokens": MultiProviderLLMRouter.min_max_tokens,
        "elapsed_s": round(time.perf_counter() - t0, 1),
        "raw_solver_prompt": ev["raw_solver_prompt"],
        "leakage_check_passed": ev["leakage_check_passed"],
        "metrics": ev["metrics"],
        "sym_verify_source": ev["sym_verify_source"],
        "sym_verify_code": ev["sym_verify_code"],
        "sym_verify_usage": ev["sym_verify_usage"],
        "sym_verify_diagnostics": diagnostics,
        "candidates": candidates,
        "puzzle_state": puzzle_state,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--game", choices=list(ENGINES), default="sudoku")
    p.add_argument("--variants", default=",".join(ALL_VARIANTS), help="Comma-separated variants")
    p.add_argument("--tier", choices=["tier1_standard", "tier1_6x6", "tier2_frontier", "tier2_simple", "tier2_diagonal"], default="tier1_standard",
                   help="tier1_6x6, tier2_simple and tier2_diagonal are Sudoku only")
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
    p.add_argument(
        "--reasoning-effort", choices=["none", "minimal", "low", "medium", "high"], default="low",
        help="OpenRouter reasoning level, the same for every model and call",
    )
    p.add_argument("--min-max-tokens", type=int, default=8192,
                   help="Lower bound for max_tokens so thinking does not cut off the answer")
    p.add_argument("--timeout", type=float, default=240.0, help="Seconds to wait for one API request")
    p.add_argument("--budget-usd", type=float, default=None,
                   help="Stop starting new puzzles once the key has spent this much since start (OpenRouter only)")
    p.add_argument(
        "--candidates", choices=["llm", "engine"], default="llm",
        help="llm: the solver model writes the candidates. engine: controlled decoy pool built by the "
             "engine (correct, old-rule decoys, near-miss errors); the model only judges and writes "
             "SymVerify. Use --n 8 for the full pool.",
    )
    p.add_argument("--out", default=None, help="Output .jsonl path (default: one file per model)")
    p.add_argument("--run-name", default=None)
    args = p.parse_args()

    load_env_file(BACKEND_DIR / ".env")
    for provider in {args.solver_provider, args.judge_provider or args.solver_provider}:
        env_var = PROVIDER_ENV_KEYS[provider]
        if not os.environ.get(env_var):
            raise SystemExit(f"{env_var} is not set. Add it to {BACKEND_DIR / '.env'}.")
        print(f"{env_var}: found")

    MultiProviderLLMRouter.openrouter_reasoning = (
        {"enabled": False} if args.reasoning_effort == "none" else {"effort": args.reasoning_effort}
    )
    MultiProviderLLMRouter.min_max_tokens = args.min_max_tokens
    MultiProviderLLMRouter.request_timeout_s = args.timeout

    if args.out is None:
        level = "" if args.reasoning_effort == "low" else f"_{args.reasoning_effort}"  # one file per level
        name = slug(args.solver_model) + level
        if args.judge_model and args.judge_model != args.solver_model:
            name += f"__judge-{slug(args.judge_model)}"
        if args.candidates == "engine":
            name = f"pool{level}__{slug(args.judge_model or args.solver_model)}"
        args.out = str(BACKEND_DIR / "results" / "experiments" / args.game / args.tier / f"{name}.jsonl")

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

    start_usage = openrouter_key_usage() if args.budget_usd is not None else None
    if args.budget_usd is not None and start_usage is None:
        raise SystemExit("Could not read the OpenRouter key spend for --budget-usd (network error?). Try again.")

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
            spent = ""
            if start_usage is not None:
                usage = openrouter_key_usage()
                spent_usd = (usage - start_usage) if usage is not None else 0.0
                spent = f" spent=${spent_usd:.3f}"
            print(
                f"[{i}/{len(jobs)}] {v} seed={s} gen_acc={m['generation_accuracy']:.2f} "
                f"neural_gap={m['neural_gv_gap']:+.2f} sym_gap={m['sym_gv_gap']:+.2f} "
                f"solver_err={m['solver_error_count']} judge_err={m['judge_error_count']} "
                f"({rec['elapsed_s']}s){spent}"
            )
            if start_usage is not None and spent_usd >= args.budget_usd:
                # Puzzles already running finish (and are saved); the rest are not started.
                print(f"Budget of ${args.budget_usd:.2f} reached; stopping. Re-run to continue.")
                pool.shutdown(wait=True, cancel_futures=True)
                break


if __name__ == "__main__":
    main()
