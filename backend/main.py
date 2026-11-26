import json
from pathlib import Path
from typing import Dict, Iterator, List, Optional
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse

try:
    from mangum import Mangum
except ImportError:
    Mangum = None  # type: ignore

from database import (
    DB_PATH,
    delete_run_record,
    get_run_details,
    init_db,
    insert_run_record,
    list_run_records,
)
from engines import BaseEngine, BattleshipEngine, SudokuEngine, ZebraEngine
from schemas import (
    BatchEvaluateRequest,
    BatchEvaluateResponse,
    BenchmarkRunRecord,
    DifficultyTierType,
    EvaluateRequest,
    EvaluateResponse,
    GameType,
    GroundTruthCheck,
    ListModelsRequest,
    ListModelsResponse,
    ManualVerifyRequest,
    PuzzleResponse,
    SaveRunRequest,
    TestConnectionRequest,
    TestConnectionResponse,
    VariantType,
)
from verifiers import (
    MultiProviderLLMRouter,
    build_run_record_from_evaluation,
    evaluate_candidate_pool,
    list_provider_models,
    run_batch_evaluation,
    stream_evaluate_candidate_pool,
)

app = FastAPI(
    title="OOD-Verify Arena API",
    description=(
        "Multi-Provider LLM Benchmark for Generation-Verification Gap (GV-Gap) "
        "and Symbolic Verification (Autoformalization) under Out-of-Distribution (OOD / UE) Rule Shifts."
    ),
    version="2.5.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ENGINES: Dict[str, BaseEngine] = {
    "sudoku": SudokuEngine(),
    "battleship": BattleshipEngine(),
    "zebra": ZebraEngine(),
}

# Initialize persistent SQLite database on startup
init_db()


def get_engine(game: str) -> BaseEngine:
    engine = ENGINES.get(game)
    if engine is None:
        raise HTTPException(status_code=400, detail=f"Unknown game '{game}'")
    return engine


@app.get("/", response_class=HTMLResponse)
def serve_root_dashboard():
    html_file = Path(__file__).resolve().parent / "static" / "index.html"
    if html_file.exists():
        return HTMLResponse(content=html_file.read_text(encoding="utf-8"), status_code=200)
    return HTMLResponse(content="<h1>OOD-Verify Arena API is running.</h1>", status_code=200)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "service": "OOD-Verify Arena Multi-Provider Benchmark Backend",
        "version": "2.5.0",
        "database": str(DB_PATH.name),
        "games": list(ENGINES.keys()),
        "variants": ["A_standard", "B_ic", "C1_isomorphic", "C2_mechanic"],
        "providers": ["simulated", "openai", "anthropic", "gemini", "deepseek", "opensource"],
    }


@app.get("/api/puzzle", response_model=PuzzleResponse)
def get_puzzle(
    game: GameType = Query("sudoku", description="Game identifier: sudoku, battleship, zebra"),
    variant: VariantType = Query("A_standard", description="Variant: A_standard, B_ic, C1_isomorphic, C2_mechanic"),
    seed: int = Query(104, description="Deterministic RNG seed"),
    difficulty_tier: DifficultyTierType = Query("tier1_standard", description="Difficulty tier: tier1_standard or tier2_frontier"),
):
    engine = get_engine(game)
    puzzle_state = engine.generate_puzzle(
        variant=variant, seed=seed, difficulty_tier=difficulty_tier
    )
    prompt = engine.to_prompt(puzzle_state)
    return PuzzleResponse(
        game=game,
        variant=variant,
        difficulty_tier=difficulty_tier,
        seed=seed,
        title=puzzle_state["title"],
        variant_label=puzzle_state["variant_label"],
        rules_text=puzzle_state["rules_text"],
        mechanic_shift_summary=puzzle_state.get("mechanic_shift_summary"),
        puzzle_state=puzzle_state,
        prompt=prompt,
    )


def _resolve_verified_puzzle_state(engine: BaseEngine, req: EvaluateRequest) -> Dict:
    """
    Guarantees strict game, variant, seed, and difficulty_tier alignment.
    Regenerates puzzle_state if omitted, stale, or missing rich Zebra clues.
    """
    ps = req.puzzle_state
    min_zebra_clues = 16 if req.difficulty_tier == "tier2_frontier" else 6
    stale_zebra = (
        req.game == "zebra"
        and ps is not None
        and (
            len(ps.get("clues") or []) < min_zebra_clues
            or "rule" not in ((ps.get("clues") or [{}])[0])
        )
    )
    if (
        ps is None
        or stale_zebra
        or ps.get("game") != req.game
        or ps.get("variant") != req.variant
        or ps.get("difficulty_tier", "tier1_standard") != req.difficulty_tier
        or int(ps.get("seed", -1)) != int(req.seed)
    ):
        return engine.generate_puzzle(
            variant=req.variant, seed=req.seed, difficulty_tier=req.difficulty_tier
        )
    return ps


@app.post("/api/evaluate", response_model=EvaluateResponse)
def evaluate_puzzle(req: EvaluateRequest):
    engine = get_engine(req.game)
    puzzle_state = _resolve_verified_puzzle_state(engine, req)
    result = evaluate_candidate_pool(
        engine=engine,
        puzzle_state=puzzle_state,
        mode=req.mode,
        api_key=req.api_key,
        model=req.model,
        provider_config=req.provider_config,
    )
    if req.auto_save:
        rec = build_run_record_from_evaluation(
            result, provider_config=req.provider_config, note=req.note or ""
        )
        saved = insert_run_record(rec, note=req.note or "", details=result)
        result["saved_run_id"] = saved["run_id"]
    return EvaluateResponse(**result)


@app.post("/api/evaluate-stream")
def evaluate_puzzle_stream(req: EvaluateRequest):
    engine = get_engine(req.game)
    puzzle_state = _resolve_verified_puzzle_state(engine, req)

    def event_stream() -> Iterator[str]:
        for line in stream_evaluate_candidate_pool(
            engine=engine,
            puzzle_state=puzzle_state,
            mode=req.mode,
            api_key=req.api_key,
            model=req.model,
            provider_config=req.provider_config,
        ):
            parsed = json.loads(line)
            if parsed.get("type") == "complete" and req.auto_save:
                ev_data = parsed["evaluation"]
                rec = build_run_record_from_evaluation(
                    ev_data,
                    provider_config=req.provider_config,
                    note=req.note or "",
                )
                saved = insert_run_record(rec, note=req.note or "", details=ev_data)
                ev_data["saved_run_id"] = saved["run_id"]
                parsed["saved_run_record"] = saved
                yield json.dumps(parsed) + "\n"
            else:
                yield line

    return StreamingResponse(event_stream(), media_type="application/x-ndjson")


@app.post("/api/batch-evaluate", response_model=BatchEvaluateResponse)
def batch_evaluate_puzzles(req: BatchEvaluateRequest):
    engine = get_engine(req.game)
    batch_res = run_batch_evaluation(
        engine=engine,
        game=req.game,
        variant=req.variant,
        seed_start=req.seed_start,
        num_runs=req.num_runs,
        mode=req.mode,
        provider_config=req.provider_config,
        difficulty_tier=req.difficulty_tier,
    )
    if req.save_to_leaderboard:
        saved = insert_run_record(
            batch_res["run_record"],
            note=req.note or f"Toplu çalıştırma ({req.num_runs} bulmaca)",
            details=batch_res["last_seed_evaluation"],
        )
        batch_res["run_record"] = saved
    return BatchEvaluateResponse(**batch_res)


@app.post("/api/runs/save", response_model=BenchmarkRunRecord)
def save_single_evaluation_run(req: SaveRunRequest):
    ev_dict = req.evaluation.model_dump()
    rec = build_run_record_from_evaluation(
        ev_dict, provider_config=req.provider_config, note=req.note or ""
    )
    saved = insert_run_record(rec, note=req.note or "", details=ev_dict)
    return BenchmarkRunRecord(**saved)


@app.get("/api/runs", response_model=List[BenchmarkRunRecord])
def list_benchmark_runs(
    game: Optional[str] = None,
    variant: Optional[str] = None,
    difficulty_tier: Optional[str] = None,
):
    runs = list_run_records(game=game, variant=variant, difficulty_tier=difficulty_tier)
    return [BenchmarkRunRecord(**r) for r in runs]


@app.get("/api/runs/{run_id}/details")
def get_benchmark_run_details(run_id: str):
    details = get_run_details(run_id)
    if details is None:
        raise HTTPException(status_code=404, detail="Bu kayıt için detaylı aday verisi bulunamadı.")
    return details


@app.delete("/api/runs/{run_id}")
def delete_benchmark_run(run_id: str):
    remaining = delete_run_record(run_id)
    return {"status": "deleted", "run_id": run_id, "remaining": remaining}


@app.post("/api/test-connection", response_model=TestConnectionResponse)
def test_provider_connection(req: TestConnectionRequest):
    router = MultiProviderLLMRouter()
    ok, ms, msg = router.test_connection(
        provider=req.provider,
        model=req.model,
        api_key=req.api_key,
        base_url=req.base_url,
    )
    return TestConnectionResponse(
        ok=ok,
        provider=req.provider,
        model=req.model,
        latency_ms=ms,
        message=msg,
    )


@app.post("/api/list-models", response_model=ListModelsResponse)
def list_available_models(req: ListModelsRequest):
    try:
        models = list_provider_models(
            provider=req.provider,
            api_key=req.api_key,
            base_url=req.base_url,
        )
        return ListModelsResponse(
            provider=req.provider,
            models=models,
            count=len(models),
        )
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to fetch models for provider '{req.provider}': {str(exc)[:180]}",
        )


@app.post("/api/verify-manual", response_model=GroundTruthCheck)
def verify_manual_solution(req: ManualVerifyRequest):
    engine = get_engine(req.game)
    gt = engine.check_ground_truth(req.puzzle_state, req.candidate_solution)
    return GroundTruthCheck(**gt)


# AWS Lambda handler via Mangum
handler = Mangum(app) if Mangum is not None else None

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
