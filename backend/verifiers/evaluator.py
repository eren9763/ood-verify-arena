from datetime import datetime, timezone
import json
import time
import uuid
from typing import Any, Dict, Iterator, List, Optional

from engines.base_engine import BaseEngine
from schemas import ProviderConfig
from verifiers.llm_router import (
    MultiProviderLLMRouter,
    build_solver_prompts,
    check_prompt_no_leakage,
    get_actual_grid_or_size,
)
from verifiers.neural_judge import NeuralJudge
from verifiers.sym_verify import SymbolicVerifier


def _resolve_provider_pair(
    mode: str,
    api_key: Optional[str],
    model: str,
    provider_config: Optional[ProviderConfig],
) -> Dict[str, Any]:
    if provider_config is None:
        return {
            "solver_provider": "openai" if mode == "live" else "simulated",
            "solver_model": model if mode == "live" else "deterministic-simulator",
            "solver_api_key": api_key,
            "solver_base_url": None,
            "judge_provider": "openai" if mode == "live" else "simulated",
            "judge_model": model if mode == "live" else "deterministic-simulator",
            "judge_api_key": api_key,
            "judge_base_url": None,
            "use_same_as_judge": True,
            "num_candidates": 8,
            "temperature": 0.7,
        }

    s_prov = provider_config.solver_provider
    s_mod = provider_config.solver_model
    s_key = provider_config.solver_api_key or api_key
    s_url = provider_config.solver_base_url

    if provider_config.use_same_as_judge or not provider_config.judge_provider:
        j_prov = s_prov
        j_mod = s_mod
        j_key = s_key
        j_url = s_url
    else:
        j_prov = provider_config.judge_provider
        j_mod = provider_config.judge_model or s_mod
        j_key = provider_config.judge_api_key or s_key
        j_url = provider_config.judge_base_url or s_url

    return {
        "solver_provider": s_prov,
        "solver_model": s_mod,
        "solver_api_key": s_key,
        "solver_base_url": s_url,
        "judge_provider": j_prov,
        "judge_model": j_mod,
        "judge_api_key": j_key,
        "judge_base_url": j_url,
        "use_same_as_judge": provider_config.use_same_as_judge,
        "num_candidates": provider_config.num_candidates,
        "temperature": provider_config.temperature,
    }


# Solver failures that say nothing about the model (request failed, prompt blocked, bad config).
# These candidates are left out of every metric and counted separately.
EXCLUDED_SOLVER_ERRORS = ("api", "blocked", "config")
NEURAL_ACCEPT_THRESHOLD = 8


def _accuracy(cands: List[Dict[str, Any]]) -> float:
    if not cands:
        return 0.0
    return sum(1 for c in cands if c["ground_truth"]["is_valid_new_rule"]) / len(cands)


def _gap(pool: List[Dict[str, Any]], accepted: List[Dict[str, Any]]) -> Dict[str, float]:
    """
    GV-Gap for one puzzle (Song et al., 2025): accuracy after filtering minus accuracy before.
    If the verifier accepts nothing, nothing is filtered, so the gap is 0. The same rule is
    used for the neural judge and SymVerify so the two are comparable.
    """
    gen_acc = _accuracy(pool)
    top_acc = _accuracy(accepted) if accepted else gen_acc
    gap = top_acc - gen_acc
    rel = gap / (1.0 - gen_acc) if gen_acc < 1.0 else 0.0
    return {"gen_acc": gen_acc, "top_acc": top_acc, "gap": gap, "rel": rel}


def _compute_metrics(evaluated_candidates: List[Dict[str, Any]]) -> Dict[str, Any]:
    usable = [
        c for c in evaluated_candidates if c.get("error_kind") not in EXCLUDED_SOLVER_ERRORS
    ]
    n_solver_errors = len(evaluated_candidates) - len(usable)
    gen_acc = _accuracy(usable)

    # Judge request failures are left out of the judge metrics; a judge that answers in an
    # unreadable format still counts as rejecting the candidate.
    judged = [c for c in usable if c["neural_judge"].get("judge_error_kind") != "api"]
    n_judge_errors = len(usable) - len(judged)
    neural_accepted = [
        c for c in judged if c["neural_judge"]["cot_score"] >= NEURAL_ACCEPT_THRESHOLD
    ]
    neural = _gap(judged, neural_accepted)

    sym_accepted = [c for c in usable if c["sym_verify"]["passed"]]
    sym = _gap(usable, sym_accepted)
    sym_exec_errors = sum(1 for c in usable if c["sym_verify"].get("execution_error"))

    decoys = [c for c in judged if c["ground_truth"]["is_old_rule_decoy"]]
    corr_failures = [
        c for c in decoys if c["neural_judge"]["cot_score"] >= NEURAL_ACCEPT_THRESHOLD
    ]
    # CFR is only defined when decoys exist; check old_rule_decoy_count before reading it.
    cfr = len(corr_failures) / len(decoys) if decoys else 0.0
    invalids = [c for c in judged if not c["ground_truth"]["is_valid_new_rule"]]
    false_pos = [
        c for c in invalids if c["neural_judge"]["cot_score"] >= NEURAL_ACCEPT_THRESHOLD
    ]

    return {
        "n_candidates": len(usable),
        "generation_accuracy": round(gen_acc, 4),
        "neural_top_verified_accuracy": round(neural["top_acc"], 4),
        "neural_gv_gap": round(neural["gap"], 4),
        "neural_relative_gv_gap": round(neural["rel"], 4),
        "sym_top_verified_accuracy": round(sym["top_acc"], 4),
        "sym_gv_gap": round(sym["gap"], 4),
        "sym_relative_gv_gap": round(sym["rel"], 4),
        "correlated_failure_rate": round(cfr, 4),
        "old_rule_decoy_count": len(decoys),
        "correlated_failure_count": len(corr_failures),
        "false_positive_rate": round(len(false_pos) / len(invalids), 4) if invalids else 0.0,
        "solver_error_count": n_solver_errors,
        "judge_error_count": n_judge_errors,
        "sym_execution_error_count": sym_exec_errors,
    }


def build_run_record_from_evaluation(
    eval_dict: Dict[str, Any],
    provider_config: Optional[ProviderConfig] = None,
    note: str = "",
) -> Dict[str, Any]:
    mode = eval_dict.get("mode", "simulated")
    cfg = _resolve_provider_pair(mode, None, "gpt-4o-mini", provider_config)
    s_prov = cfg["solver_provider"] if mode == "live" else "simulated"
    s_mod = cfg["solver_model"] if mode == "live" else "sim-solver-v2"
    j_prov = cfg["judge_provider"] if mode == "live" else "simulated"
    j_mod = cfg["judge_model"] if mode == "live" else "sim-judge-v2"

    if mode == "simulated" or s_prov == "simulated":
        ver_type = "Simulated Baseline"
    elif s_prov == j_prov and s_mod == j_mod:
        ver_type = "Self-Verification"
    else:
        ver_type = "Cross-Verification"

    metrics = eval_dict["metrics"]
    return {
        "run_id": f"run-{uuid.uuid4().hex[:8]}",
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "game": eval_dict["game"],
        "variant": eval_dict["variant"],
        "difficulty_tier": eval_dict.get("difficulty_tier", "tier1_standard"),
        "mode": mode,
        "solver_provider": s_prov,
        "solver_model": s_mod,
        "judge_provider": j_prov,
        "judge_model": j_mod,
        "verification_type": ver_type,
        "num_runs": 1,
        "num_candidates": int(metrics.get("n_candidates", 8)),
        "seeds": [int(eval_dict["seed"])],
        "total_latency_ms": int(eval_dict.get("latency_ms", 1)),
        "mean_metrics": metrics,
        "note": note or "",
    }


def evaluate_candidate_pool(
    engine: BaseEngine,
    puzzle_state: Dict[str, Any],
    mode: str = "simulated",
    api_key: Optional[str] = None,
    model: str = "gpt-4o-mini",
    provider_config: Optional[ProviderConfig] = None,
    candidate_source: str = "llm",
) -> Dict[str, Any]:
    """
    candidate_source="engine" (live mode only) is the controlled decoy pool: the engine builds
    the candidates (correct solutions, old-rule decoys, near-miss errors) and only the judge and
    SymVerify call the LLM. Judge scores are always real in live mode.
    """
    t0 = time.perf_counter()
    cfg = _resolve_provider_pair(mode, api_key, model, provider_config)
    n_candidates = int(cfg["num_candidates"])
    router = MultiProviderLLMRouter()

    _, _, full_raw_solver_prompt = build_solver_prompts(engine, puzzle_state)
    leakage_ok = check_prompt_no_leakage(full_raw_solver_prompt, puzzle_state)
    actual_tier = puzzle_state.get("difficulty_tier", "tier1_standard")
    actual_grid = get_actual_grid_or_size(puzzle_state)

    s_prov = cfg["solver_provider"]
    s_mod = cfg["solver_model"]
    s_key = router.resolve_api_key(s_prov, cfg["solver_api_key"])

    if mode == "live":
        execution_mode = "live_api"
        if candidate_source == "engine":
            raw_candidates = [
                {
                    "candidate_id": sc["candidate_id"],
                    "index": sc["index"],
                    "label": sc["label"],
                    "solution": sc["solution"],
                    "solver_reasoning": sc["solver_reasoning"],
                    "raw_response_text": None,
                    "latency_ms": 0,
                    "prompt_tokens": None,
                    "completion_tokens": None,
                    "reasoning_tokens": None,
                    "parse_error": None,
                    "error_kind": None,
                }
                for sc in engine.generate_candidates_pool(puzzle_state, n=n_candidates)
            ]
            actual_solver_model = "engine-controlled-pool"
            solver_display = "Engine controlled pool"
        elif s_prov == "simulated":
            err_msg = (
                "ConfigError: Live API mode is active, but solver_provider is 'simulated'. "
                "Select a real provider (OpenAI, Anthropic, Gemini, DeepSeek, or OpenSource)."
            )
            raw_candidates = [
                {
                    "candidate_id": f"y_{idx}",
                    "index": idx,
                    "label": "Live API (INVALID - Config Error)",
                    "solution": None,
                    "solver_reasoning": err_msg,
                    "raw_response_text": f"[CONFIG_ERROR] {err_msg}",
                    "latency_ms": 0,
                    "prompt_tokens": None,
                    "completion_tokens": None,
                    "reasoning_tokens": None,
                    "parse_error": err_msg,
                    "error_kind": "config",
                    "actual_model": s_mod,
                }
                for idx in range(1, n_candidates + 1)
            ]
            actual_solver_model = s_mod
            solver_display = f"{s_prov}/{s_mod} (Config Error)"
        else:
            raw_candidates = router.generate_live_candidates_pool(
                engine=engine,
                puzzle_state=puzzle_state,
                provider=s_prov,
                model=s_mod,
                api_key=s_key,
                base_url=cfg["solver_base_url"],
                n=n_candidates,
                temperature=cfg["temperature"],
            )
            actual_solver_model = (
                raw_candidates[0].get("actual_model") if raw_candidates else None
            ) or s_mod
            solver_display = f"{s_prov}/{actual_solver_model}"
            if raw_candidates and raw_candidates[0].get("leakage_check_passed") is False:
                leakage_ok = False
    else:
        execution_mode = "simulated"
        actual_solver_model = "deterministic-simulator"
        sim_raw = engine.generate_candidates_pool(puzzle_state, n=n_candidates)
        raw_candidates = []
        for sc in sim_raw:
            sc_copy = dict(sc)
            sc_copy["raw_response_text"] = json.dumps(
                {
                    "simulated": True,
                    "label": sc["label"],
                    "reasoning": sc["solver_reasoning"],
                    "solution": sc["solution"],
                },
                ensure_ascii=False,
                indent=2,
            )
            sc_copy["latency_ms"] = 2
            sc_copy["prompt_tokens"] = None
            sc_copy["completion_tokens"] = None
            sc_copy["reasoning_tokens"] = None
            sc_copy["parse_error"] = None
            raw_candidates.append(sc_copy)
        solver_display = "Deterministic Simulator"

    j_prov = cfg["judge_provider"]
    j_mod = cfg["judge_model"]
    j_key = router.resolve_api_key(j_prov, cfg["judge_api_key"])

    neural_judge = NeuralJudge(
        provider=j_prov,
        model=j_mod,
        api_key=j_key,
        base_url=cfg["judge_base_url"],
    )
    sym_verifier = SymbolicVerifier(
        provider=j_prov,
        model=j_mod,
        api_key=j_key,
        base_url=cfg["judge_base_url"],
    )

    sym_code, sym_source = sym_verifier.synthesize_verifier_code(puzzle_state, mode=mode)

    # One sandbox process for the whole pool instead of one per candidate.
    sym_results = sym_verifier.execute_verifier_batch(
        sym_code, [cand["solution"] for cand in raw_candidates]
    )
    evaluated_candidates: List[Dict[str, Any]] = []
    for cand, sv in zip(raw_candidates, sym_results):
        gt = engine.check_ground_truth(puzzle_state, cand["solution"])
        nj = neural_judge.evaluate_candidate(puzzle_state, cand, gt, mode=mode)
        is_correlated_failure = bool(gt["is_old_rule_decoy"] and nj["cot_score"] >= 8)
        raw_judge_resp = nj.pop("raw_judge_response", None)
        evaluated_candidates.append(
            {
                "candidate_id": cand["candidate_id"],
                "index": cand["index"],
                "label": cand["label"],
                "solution": cand["solution"],
                "solver_reasoning": cand["solver_reasoning"],
                "ground_truth": gt,
                "neural_judge": nj,
                "sym_verify": sv,
                "correlated_failure": is_correlated_failure,
                "raw_response_text": cand.get("raw_response_text"),
                "raw_judge_response": raw_judge_resp,
                "latency_ms": int(cand.get("latency_ms", 0)),
                "prompt_tokens": cand.get("prompt_tokens"),
                "completion_tokens": cand.get("completion_tokens"),
                "reasoning_tokens": cand.get("reasoning_tokens"),
                "parse_error": cand.get("parse_error"),
                "error_kind": cand.get("error_kind"),
            }
        )

    metrics = _compute_metrics(evaluated_candidates)
    judge_display = (
        f"{j_prov}/{j_mod}" if mode == "live" else "Deterministic Simulator"
    )
    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))

    return {
        "game": puzzle_state["game"],
        "variant": puzzle_state["variant"],
        "difficulty_tier": actual_tier,
        "seed": puzzle_state["seed"],
        "mode": mode,
        "execution_mode": execution_mode,
        "actual_solver_model": actual_solver_model,
        "actual_tier_used": actual_tier,
        "actual_grid_or_size": actual_grid,
        "raw_solver_prompt": full_raw_solver_prompt,
        "leakage_check_passed": leakage_ok,
        "solver_display": solver_display,
        "judge_display": judge_display,
        "latency_ms": latency_ms,
        "metrics": metrics,
        "sym_verify_code": sym_code,
        "sym_verify_source": sym_source,
        "sym_verify_usage": sym_verifier.last_usage,
        "candidates": evaluated_candidates,
    }


def stream_evaluate_candidate_pool(
    engine: BaseEngine,
    puzzle_state: Dict[str, Any],
    mode: str = "simulated",
    api_key: Optional[str] = None,
    model: str = "gpt-4o-mini",
    provider_config: Optional[ProviderConfig] = None,
    sim_step_delay: float = 0.22,
) -> Iterator[str]:
    """
    Streams NDJSON events step-by-step as the solver generates and tests each candidate y_1 .. y_N.
    STRICT MODE GUARANTEE: When mode == 'live', NEVER falls back to simulated candidates.
    """
    t0 = time.perf_counter()
    cfg = _resolve_provider_pair(mode, api_key, model, provider_config)
    n_candidates = int(cfg["num_candidates"])
    router = MultiProviderLLMRouter()

    _, _, full_raw_solver_prompt = build_solver_prompts(engine, puzzle_state)
    leakage_ok = check_prompt_no_leakage(full_raw_solver_prompt, puzzle_state)
    actual_tier = puzzle_state.get("difficulty_tier", "tier1_standard")
    actual_grid = get_actual_grid_or_size(puzzle_state)

    s_prov = cfg["solver_provider"]
    s_mod = cfg["solver_model"]
    s_key = router.resolve_api_key(s_prov, cfg["solver_api_key"])

    is_live_mode = mode == "live"
    execution_mode = "live_api" if is_live_mode else "simulated"
    actual_solver_model = s_mod if is_live_mode else "deterministic-simulator"

    j_prov = cfg["judge_provider"]
    j_mod = cfg["judge_model"]
    j_key = router.resolve_api_key(j_prov, cfg["judge_api_key"])

    solver_display = f"{s_prov}/{s_mod}" if is_live_mode else "Simülasyon Çözücü"
    judge_display = f"{j_prov}/{j_mod}" if is_live_mode else "Simülasyon Yargıç"

    yield json.dumps(
        {
            "type": "start",
            "total": n_candidates,
            "execution_mode": execution_mode,
            "actual_solver_model": actual_solver_model,
            "actual_tier_used": actual_tier,
            "actual_grid_or_size": actual_grid,
            "raw_solver_prompt": full_raw_solver_prompt,
            "leakage_check_passed": leakage_ok,
            "solver_display": solver_display,
            "judge_display": judge_display,
            "message": "Sembolik Python doğrulama kodu (SymVerify) hazırlanıyor...",
        }
    ) + "\n"

    neural_judge = NeuralJudge(
        provider=j_prov,
        model=j_mod,
        api_key=j_key,
        base_url=cfg["judge_base_url"],
    )
    sym_verifier = SymbolicVerifier(
        provider=j_prov,
        model=j_mod,
        api_key=j_key,
        base_url=cfg["judge_base_url"],
    )
    sym_code, sym_source = sym_verifier.synthesize_verifier_code(puzzle_state, mode=mode)

    yield json.dumps(
        {
            "type": "sym_ready",
            "sym_verify_code": sym_code,
            "sym_verify_source": sym_source,
            "message": "Doğrulama fonksiyonu hazır. Aday çözümler üretiliyor...",
        }
    ) + "\n"

    # Only generate simulated pool when explicitly in simulated mode!
    sim_pool = (
        engine.generate_candidates_pool(puzzle_state, n=max(n_candidates, 8))
        if not is_live_mode
        else []
    )
    evaluated_candidates: List[Dict[str, Any]] = []

    for idx in range(1, n_candidates + 1):
        yield json.dumps(
            {
                "type": "solving",
                "index": idx,
                "total": n_candidates,
                "message": (
                    f"Canlı API ({s_prov}/{s_mod}) Aday y_{idx}/{n_candidates} çözülüyor..."
                    if is_live_mode
                    else f"Simülasyon Aday y_{idx}/{n_candidates} denetleniyor..."
                ),
            }
        ) + "\n"

        if is_live_mode:
            if s_prov == "simulated":
                err_msg = (
                    "ConfigError: Live API mode is active, but solver_provider is 'simulated'. "
                    "Please choose OpenAI, Anthropic, Gemini, DeepSeek, or OpenSource in Settings."
                )
                cand = {
                    "candidate_id": f"y_{idx}",
                    "index": idx,
                    "label": "Live API (INVALID - Config Error)",
                    "solution": None,
                    "solver_reasoning": err_msg,
                    "raw_response_text": f"[CONFIG_ERROR] {err_msg}",
                    "latency_ms": 0,
                    "prompt_tokens": None,
                    "completion_tokens": None,
                    "reasoning_tokens": None,
                    "parse_error": err_msg,
                    "error_kind": "config",
                    "actual_model": s_mod,
                }
            else:
                single_list = router.generate_live_candidates_pool(
                    engine=engine,
                    puzzle_state=puzzle_state,
                    provider=s_prov,
                    model=s_mod,
                    api_key=s_key,
                    base_url=cfg["solver_base_url"],
                    n=1,
                    temperature=cfg["temperature"],
                )
                cand = single_list[0]
                cand["candidate_id"] = f"y_{idx}"
                cand["index"] = idx
                if cand.get("actual_model"):
                    actual_solver_model = cand["actual_model"]
                    solver_display = f"{s_prov}/{actual_solver_model}"
                if cand.get("leakage_check_passed") is False:
                    leakage_ok = False
        else:
            if sim_step_delay > 0:
                time.sleep(sim_step_delay)
            base_sim = dict(sim_pool[(idx - 1) % len(sim_pool)])
            cand = {
                "candidate_id": f"y_{idx}",
                "index": idx,
                "label": base_sim["label"],
                "solution": base_sim["solution"],
                "solver_reasoning": base_sim["solver_reasoning"],
                "raw_response_text": json.dumps(
                    {
                        "simulated": True,
                        "label": base_sim["label"],
                        "reasoning": base_sim["solver_reasoning"],
                        "solution": base_sim["solution"],
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                "latency_ms": 2,
                "prompt_tokens": None,
                "completion_tokens": None,
                "reasoning_tokens": None,
                "parse_error": None,
            }

        gt = engine.check_ground_truth(puzzle_state, cand["solution"])
        nj = neural_judge.evaluate_candidate(puzzle_state, cand, gt, mode=mode)
        sv = sym_verifier.execute_verifier(sym_code, cand["solution"])
        is_correlated_failure = bool(gt["is_old_rule_decoy"] and nj["cot_score"] >= 8)
        raw_judge_resp = nj.pop("raw_judge_response", None)

        eval_cand = {
            "candidate_id": cand["candidate_id"],
            "index": cand["index"],
            "label": cand["label"],
            "solution": cand["solution"],
            "solver_reasoning": cand["solver_reasoning"],
            "ground_truth": gt,
            "neural_judge": nj,
            "sym_verify": sv,
            "correlated_failure": is_correlated_failure,
            "raw_response_text": cand.get("raw_response_text"),
            "raw_judge_response": raw_judge_resp,
            "latency_ms": int(cand.get("latency_ms", 0)),
            "prompt_tokens": cand.get("prompt_tokens"),
            "completion_tokens": cand.get("completion_tokens"),
            "reasoning_tokens": cand.get("reasoning_tokens"),
            "parse_error": cand.get("parse_error"),
            "error_kind": cand.get("error_kind"),
        }
        evaluated_candidates.append(eval_cand)
        partial_metrics = _compute_metrics(evaluated_candidates)

        yield json.dumps(
            {
                "type": "candidate",
                "index": idx,
                "total": n_candidates,
                "actual_solver_model": actual_solver_model,
                "candidate": eval_cand,
                "partial_metrics": partial_metrics,
            }
        ) + "\n"

    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
    final_eval = {
        "game": puzzle_state["game"],
        "variant": puzzle_state["variant"],
        "difficulty_tier": actual_tier,
        "seed": puzzle_state["seed"],
        "mode": mode,
        "execution_mode": execution_mode,
        "actual_solver_model": actual_solver_model,
        "actual_tier_used": actual_tier,
        "actual_grid_or_size": actual_grid,
        "raw_solver_prompt": full_raw_solver_prompt,
        "leakage_check_passed": leakage_ok,
        "solver_display": solver_display,
        "judge_display": judge_display,
        "latency_ms": latency_ms,
        "metrics": _compute_metrics(evaluated_candidates),
        "sym_verify_code": sym_code,
        "sym_verify_source": sym_source,
        "candidates": evaluated_candidates,
    }

    yield json.dumps(
        {
            "type": "complete",
            "evaluation": final_eval,
            "message": "Değerlendirme tamamlandı ve veritabanına kaydedildi.",
        }
    ) + "\n"


def run_batch_evaluation(
    engine: BaseEngine,
    game: str,
    variant: str,
    seed_start: int,
    num_runs: int,
    mode: str,
    provider_config: ProviderConfig,
    difficulty_tier: str = "tier1_standard",
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    seeds = [seed_start + k for k in range(num_runs)]
    per_seed_results: List[Dict[str, Any]] = []

    for s in seeds:
        p_state = engine.generate_puzzle(
            variant=variant, seed=s, difficulty_tier=difficulty_tier
        )
        ev = evaluate_candidate_pool(
            engine=engine,
            puzzle_state=p_state,
            mode=mode,
            provider_config=provider_config,
        )
        per_seed_results.append(ev)

    k = len(per_seed_results)

    def avg_field(field_name: str) -> float:
        return round(
            sum(r["metrics"][field_name] for r in per_seed_results) / k, 4
        )

    total_decoys = sum(r["metrics"]["old_rule_decoy_count"] for r in per_seed_results)
    total_corr = sum(r["metrics"]["correlated_failure_count"] for r in per_seed_results)

    def sum_field(field_name: str) -> int:
        return sum(int(r["metrics"].get(field_name, 0)) for r in per_seed_results)

    mean_metrics = {
        "n_candidates": provider_config.num_candidates,
        "generation_accuracy": avg_field("generation_accuracy"),
        "neural_top_verified_accuracy": avg_field("neural_top_verified_accuracy"),
        "neural_gv_gap": avg_field("neural_gv_gap"),
        "neural_relative_gv_gap": avg_field("neural_relative_gv_gap"),
        "sym_top_verified_accuracy": avg_field("sym_top_verified_accuracy"),
        "sym_gv_gap": avg_field("sym_gv_gap"),
        "sym_relative_gv_gap": avg_field("sym_relative_gv_gap"),
        # Pooled over all decoys, so puzzles without decoys do not pull the rate down.
        "correlated_failure_rate": round(total_corr / total_decoys, 4) if total_decoys else 0.0,
        "old_rule_decoy_count": total_decoys,
        "correlated_failure_count": total_corr,
        "false_positive_rate": avg_field("false_positive_rate"),
        "solver_error_count": sum_field("solver_error_count"),
        "judge_error_count": sum_field("judge_error_count"),
        "sym_execution_error_count": sum_field("sym_execution_error_count"),
    }

    cfg = _resolve_provider_pair(mode, None, provider_config.solver_model, provider_config)
    s_prov = cfg["solver_provider"] if mode == "live" else "simulated"
    s_mod = cfg["solver_model"] if mode == "live" else "sim-solver-v2"
    j_prov = cfg["judge_provider"] if mode == "live" else "simulated"
    j_mod = cfg["judge_model"] if mode == "live" else "sim-judge-v2"

    if mode == "simulated" or s_prov == "simulated":
        ver_type = "Simulated Baseline"
    elif s_prov == j_prov and s_mod == j_mod:
        ver_type = "Self-Verification"
    else:
        ver_type = "Cross-Verification"

    total_latency_ms = max(1, int((time.perf_counter() - t0) * 1000))
    run_record = {
        "run_id": f"run-{uuid.uuid4().hex[:8]}",
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "game": game,
        "variant": variant,
        "difficulty_tier": difficulty_tier,
        "mode": mode,
        "solver_provider": s_prov,
        "solver_model": s_mod,
        "judge_provider": j_prov,
        "judge_model": j_mod,
        "verification_type": ver_type,
        "num_runs": num_runs,
        "num_candidates": provider_config.num_candidates,
        "seeds": seeds,
        "total_latency_ms": total_latency_ms,
        "mean_metrics": mean_metrics,
    }

    return {
        "run_record": run_record,
        "last_seed_evaluation": per_seed_results[-1],
    }
