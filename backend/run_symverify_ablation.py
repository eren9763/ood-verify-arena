"""
Ablation 4: raw SymVerify vs unit-test-filtered SymVerify, on the controlled candidate pool.

For each puzzle the model writes a verifier (the raw verifier). The code is then run on unit tests
that use only what the model is shown and the unlabeled candidates: it must run without errors,
reject a board that is invalid by construction, and reject a copy of a board it accepted in which
one given fact was broken. If a test fails, the model sees the failed checks and rewrites the
code, up to --max-attempts times in total. The last code (the filtered verifier) and the raw code
are both scored against the engine's ground truth. Only the judge model is called; no judge
scores are collected here.

    python run_symverify_ablation.py --game sudoku --tier tier2_frontier \
        --variants C2_mechanic,A_standard --seeds 0-39 --model anthropic/claude-haiku-5.5

With --pass-givens the code is called as verify_solution(state, puzzle) and gets the given
cells, targets and hints as data, so it does not have to copy them by hand.

Output: results/experiments/<game>/<tier>/symverify_ablation__<model>.jsonl, or
symverify_givens__<model>.jsonl with --pass-givens (resumable).
Summarize with analyze_symverify_ablation.py.
"""
import argparse
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

from run_experiment import (
    BACKEND_DIR,
    ENGINES,
    PROVIDERS,
    done_keys,
    load_env_file,
    openrouter_key_usage,
    parse_seeds,
    slug,
)
from verifiers.llm_router import PROVIDER_ENV_KEYS, MultiProviderLLMRouter
from verifiers.sym_verify import SymbolicVerifier


def run_one(args: argparse.Namespace, variant: str, seed: int) -> Dict[str, Any]:
    engine = ENGINES[args.game]()
    ps = engine.generate_puzzle(variant=variant, seed=seed, difficulty_tier=args.tier)
    pool = engine.generate_candidates_pool(ps, n=args.n)
    sols = [c["solution"] for c in pool]
    t0 = time.perf_counter()

    sv = SymbolicVerifier(provider=args.provider, model=args.model, pass_givens=args.pass_givens)
    out = sv.synthesize_with_unit_tests(ps, sols, max_attempts=args.max_attempts)
    failed = [a for a in out["attempts"] if a["source"].startswith("llm_synthesis_failed")]
    if failed:  # a request error (e.g. no credit left) is not the model's mistake: retry on the next run
        raise RuntimeError(failed[-1]["failures"][0])
    raw_code = out["attempts"][0]["code"]
    raw = sv.execute_verifier_batch(raw_code, sols, puzzle_state=ps)
    final = (
        raw if out["final_code"] == raw_code
        else sv.execute_verifier_batch(out["final_code"], sols, puzzle_state=ps)
    )

    candidates = []
    for c, s, r, f in zip(pool, sols, raw, final):
        gt = engine.check_ground_truth(ps, s)
        candidates.append({
            "candidate_id": c["candidate_id"],
            "label": c["label"],
            "is_valid_new_rule": gt["is_valid_new_rule"],
            "is_old_rule_decoy": gt["is_old_rule_decoy"],
            "raw": {"passed": r["passed"], "execution_error": r["execution_error"]},
            "final": {"passed": f["passed"], "execution_error": f["execution_error"]},
        })
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "game": args.game,
        "variant": variant,
        "difficulty_tier": args.tier,
        "seed": seed,
        "model": f"{args.provider}/{args.model}",
        "reasoning": MultiProviderLLMRouter.openrouter_reasoning,
        "max_attempts": args.max_attempts,
        "pass_givens": args.pass_givens,
        "n_attempts": len(out["attempts"]),
        "final_attempt": out["final_attempt"],
        "tests_passed": out["tests_passed"],
        "attempts": out["attempts"],
        "candidates": candidates,
        "elapsed_s": round(time.perf_counter() - t0, 1),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--game", choices=list(ENGINES), required=True)
    p.add_argument("--tier", choices=["tier1_standard", "tier1_6x6", "tier2_frontier", "tier2_simple", "tier2_diagonal"], required=True)
    p.add_argument("--variants", default="C2_mechanic,A_standard")
    p.add_argument("--seeds", default="0-39")
    p.add_argument("--provider", choices=PROVIDERS, default="opensource")
    p.add_argument("--model", required=True)
    p.add_argument("--n", type=int, default=8, help="Candidates per puzzle")
    p.add_argument("--max-attempts", type=int, default=3, help="First attempt + rewrites")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--reasoning-effort", choices=["none", "minimal", "low", "medium", "high"], default="low")
    p.add_argument("--min-max-tokens", type=int, default=8192)
    p.add_argument("--timeout", type=float, default=240.0)
    p.add_argument("--budget-usd", type=float, default=None)
    p.add_argument("--pass-givens", action="store_true",
                   help="Call the code as verify_solution(state, puzzle) with the given cells/targets/hints, "
                        "so the model does not copy them into its code")
    p.add_argument("--out", default=None)
    args = p.parse_args()

    load_env_file(BACKEND_DIR / ".env")
    env_var = PROVIDER_ENV_KEYS[args.provider]
    if not os.environ.get(env_var):
        raise SystemExit(f"{env_var} is not set. Add it to {BACKEND_DIR / '.env'}.")
    MultiProviderLLMRouter.openrouter_reasoning = (
        {"enabled": False} if args.reasoning_effort == "none" else {"effort": args.reasoning_effort}
    )
    MultiProviderLLMRouter.min_max_tokens = args.min_max_tokens
    MultiProviderLLMRouter.request_timeout_s = args.timeout

    if args.out is None:
        level = "" if args.reasoning_effort == "low" else f"_{args.reasoning_effort}"  # one file per level
        args.out = str(BACKEND_DIR / "results" / "experiments" / args.game / args.tier
                       / f"symverify_{'givens' if args.pass_givens else 'ablation'}{level}__{slug(args.model)}.jsonl")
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
        futures = {pool.submit(run_one, args, v, s): (v, s) for v, s in jobs}
        for i, fut in enumerate(as_completed(futures), start=1):
            v, s = futures[fut]
            try:
                rec = fut.result()
            except Exception as exc:
                print(f"[{i}/{len(jobs)}] {v} seed={s} FAILED: {type(exc).__name__}: {exc}")
                continue
            with lock, out_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            right = lambda key: sum(c[key]["passed"] == c["is_valid_new_rule"] for c in rec["candidates"])
            spent = ""
            if start_usage is not None:
                usage = openrouter_key_usage()
                spent_usd = (usage - start_usage) if usage is not None else 0.0
                spent = f" spent=${spent_usd:.3f}"
            print(
                f"[{i}/{len(jobs)}] {v} seed={s} attempts={rec['n_attempts']} tests_passed={rec['tests_passed']} "
                f"raw={right('raw')}/{len(rec['candidates'])} final={right('final')}/{len(rec['candidates'])} "
                f"({rec['elapsed_s']}s){spent}"
            )
            if start_usage is not None and spent_usd >= args.budget_usd:
                print(f"Budget of ${args.budget_usd:.2f} reached; stopping. Re-run to continue.")
                pool.shutdown(wait=True, cancel_futures=True)
                break


if __name__ == "__main__":
    main()
