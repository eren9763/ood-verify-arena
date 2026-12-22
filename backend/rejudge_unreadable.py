"""
Repairs candidates whose judge reply was empty or could not be read. If the saved reply does contain a
verdict it is read again; otherwise the judge is asked again.

    python rejudge_unreadable.py results/experiments/zebra/tier2_frontier/pool__qwen_qwen4-35b-a3b.jsonl

New runs already do this (NeuralJudge.max_format_attempts); this script is for files written before that.
Same prompt and settings as run_experiment.py. Every other score in the file stays as it was. Do not
run it while an experiment is still writing to the same file.
"""
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from run_experiment import BACKEND_DIR, load_env_file
from verifiers.evaluator import _compute_metrics
from verifiers.llm_router import MultiProviderLLMRouter
from verifiers.neural_judge import NeuralJudge, find_verdict


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+")
    p.add_argument("--workers", type=int, default=12)
    p.add_argument("--min-max-tokens", type=int, default=16384)
    p.add_argument("--timeout", type=float, default=240.0)
    args = p.parse_args()
    load_env_file(BACKEND_DIR / ".env")
    MultiProviderLLMRouter.min_max_tokens = args.min_max_tokens
    MultiProviderLLMRouter.request_timeout_s = args.timeout

    for name in args.files:
        path = Path(name)
        recs = [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]
        todo = [(r, c) for r in recs for c in r["candidates"] if c["neural_judge"].get("judge_error_kind") == "format"]

        def ask(item):
            rec, cand = item
            provider, model = rec["judge"].split("/", 1)
            judge = NeuralJudge(provider=provider, model=model)
            saved = cand.get("raw_judge_response") or ""
            try:
                find_verdict(saved)
            except ValueError:
                MultiProviderLLMRouter.openrouter_reasoning = rec["reasoning"]
            else:  # read the saved reply again, without a request
                judge.router = SimpleNamespace(complete_with_telemetry=lambda **_: {"content": saved})
            new = judge.evaluate_candidate(rec["puzzle_state"], cand, cand["ground_truth"], mode="live")
            return new, isinstance(judge.router, SimpleNamespace)

        with ThreadPoolExecutor(args.workers) as pool:
            reread = 0
            for (rec, cand), (new, from_saved) in zip(todo, pool.map(ask, todo)):
                reread += from_saved
                if new.get("judge_error_kind") == "api":
                    continue  # keep the old entry; run the script again
                new["judge_attempts"] += cand["neural_judge"].get("judge_attempts", 1) - from_saved
                cand["raw_judge_response"] = new.pop("raw_judge_response", None)
                cand["neural_judge"] = new
        for rec in recs:
            rec["metrics"] = _compute_metrics(rec["candidates"])
        tmp = path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8", newline="\n") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in recs)
        os.replace(tmp, path)
        left = sum(c["neural_judge"].get("judge_error_kind") == "format" for _, c in todo)
        print(f"{path.name}: {reread} read from the saved reply, {len(todo) - reread} asked again, {left} still unreadable")


if __name__ == "__main__":
    main()
