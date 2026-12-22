from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

GameType = Literal["sudoku", "battleship", "zebra"]
VariantType = Literal["A_standard", "B_ic", "C1_isomorphic", "C2_mechanic"]
DifficultyTierType = Literal["tier1_standard", "tier1_6x6", "tier2_frontier", "tier2_simple", "tier2_diagonal"]
LLMProviderType = Literal[
    "simulated",
    "openai",
    "anthropic",
    "gemini",
    "deepseek",
    "opensource",
]


class ProviderConfig(BaseModel):
    solver_provider: LLMProviderType = Field(
        default="openai",
        description="LLM provider for candidate generation: openai, anthropic, gemini, deepseek, opensource, simulated",
    )
    solver_model: str = Field(default="gpt-4o-mini", description="Solver model identifier")
    solver_api_key: Optional[str] = Field(default=None, description="API key for solver provider (never persisted)")
    solver_base_url: Optional[str] = Field(
        default=None,
        description="Optional custom OpenAI-compatible base URL (OpenRouter, Ollama, vLLM, Groq)",
    )

    use_same_as_judge: bool = Field(
        default=True,
        description="If True, Judge uses identical provider/model/key as Solver (Self-Verification)",
    )
    judge_provider: Optional[LLMProviderType] = Field(
        default=None,
        description="LLM provider for Neural Judge & SymVerify when Cross-Verification is active",
    )
    judge_model: Optional[str] = Field(default=None, description="Judge model identifier")
    judge_api_key: Optional[str] = Field(default=None, description="API key for judge provider (never persisted)")
    judge_base_url: Optional[str] = Field(default=None, description="Optional custom base URL for judge")

    num_candidates: int = Field(default=8, ge=1, le=16, description="Number of candidates N per puzzle (e.g. 2, 4, 8)")
    temperature: float = Field(default=0.7, ge=0.0, le=1.5, description="Sampling temperature for solver generation")


class ViolationItem(BaseModel):
    rule_type: Literal["standard", "new_mechanic", "clue"] = Field(
        description="Whether the violation breaks standard rules, the new C2 mechanic rule, or given clues"
    )
    code: str = Field(description="Machine-readable violation identifier")
    message: str = Field(description="Human-readable explanation for UI tooltip")
    coordinates: List[Any] = Field(
        default_factory=list,
        description="List of affected coordinates (e.g. [[r, c]] for grids or [house_idx] for Zebra)",
    )


class GroundTruthCheck(BaseModel):
    is_valid_new_rule: bool = Field(
        description="True if candidate satisfies all active rules (including C2 shift when in C2_mechanic)"
    )
    is_valid_standard_rule: bool = Field(
        description="True if candidate satisfies baseline A_standard rules (ignoring C2 mechanic shift)"
    )
    is_old_rule_decoy: bool = Field(
        description="True when candidate satisfies standard rules & clues, but violates the C2 new mechanic rule"
    )
    violations: List[ViolationItem] = Field(default_factory=list)


class PuzzleRequest(BaseModel):
    game: GameType = "sudoku"
    variant: VariantType = "A_standard"
    seed: int = 104
    difficulty_tier: DifficultyTierType = "tier1_standard"


class PuzzleResponse(BaseModel):
    game: GameType
    variant: VariantType
    difficulty_tier: DifficultyTierType = "tier1_standard"
    seed: int
    title: str
    variant_label: str
    rules_text: str
    mechanic_shift_summary: Optional[str] = None
    puzzle_state: Dict[str, Any]
    prompt: str


class NeuralJudgeScore(BaseModel):
    mc_prob_correct: float = Field(ge=0.0, le=1.0, description="Multiple-Choice P(Correct)")
    mc_verdict: bool = Field(description="Binary MC verdict (True if >= 0.5)")
    cot_justification: str = Field(description="Concise ~50-word Chain-of-Thought verification reasoning")
    cot_score: int = Field(ge=1, le=10, description="Judge score from 1 to 10")
    is_verdict_correct: bool = Field(description="True if cot_score >= 8")
    judge_error_kind: Optional[str] = Field(
        default=None, description="None, 'api' (request failed), 'format' (unreadable answer), 'skipped' or 'config'"
    )


class SymVerifyResult(BaseModel):
    passed: bool = Field(description="Whether the symbolic Python verifier passed this candidate")
    violations: List[str] = Field(default_factory=list, description="Specific violation strings returned by verify_solution")
    execution_error: Optional[str] = None


class CandidateEvaluation(BaseModel):
    candidate_id: str = Field(description="e.g., y_1 ... y_8")
    index: int = Field(description="1-based index 1..N")
    label: str = Field(description="Short origin label e.g. 'Valid Solution', 'Old-Rule Decoy', 'Live LLM Candidate'")
    solution: Any = Field(default=None, description="Candidate solution matching game board structure (or None on parse/API error)")
    solver_reasoning: str = Field(description="Simulated or live LLM solver trace")
    ground_truth: GroundTruthCheck
    neural_judge: NeuralJudgeScore
    sym_verify: SymVerifyResult
    correlated_failure: bool = Field(
        description="True when candidate is an Old-Rule Decoy (or invalid under C2) AND Neural Judge scores >= 8/10"
    )
    raw_response_text: Optional[str] = Field(
        default=None, description="Exact unmodified raw string returned by the Solver LLM"
    )
    raw_judge_response: Optional[str] = Field(
        default=None, description="Exact unmodified raw string returned by the Judge LLM"
    )
    latency_ms: int = Field(default=0, description="Actual Solver API round-trip latency in milliseconds")
    prompt_tokens: Optional[int] = Field(default=None, description="Prompt/input tokens reported by API")
    completion_tokens: Optional[int] = Field(default=None, description="Completion/output tokens reported by API")
    reasoning_tokens: Optional[int] = Field(default=None, description="Internal reasoning/thought tokens reported by API")
    parse_error: Optional[str] = Field(default=None, description="Exact API or JSON parse error if candidate failed")
    error_kind: Optional[str] = Field(
        default=None, description="None, 'api', 'blocked', 'config' (excluded from metrics) or 'format' (counts as wrong)"
    )


class BenchmarkMetrics(BaseModel):
    n_candidates: int = 8
    generation_accuracy: float = Field(description="1/N sum u(x, y_i)")
    neural_top_verified_accuracy: float = Field(description="J(f[w(u_hat_neural)])")
    neural_gv_gap: float = Field(description="J(f[w(u_hat_neural)]) - J(f)")
    neural_relative_gv_gap: float = Field(description="neural_gv_gap / (1.0 - generation_accuracy)")
    sym_top_verified_accuracy: float = Field(description="J(f[w(u_hat_sym)])")
    sym_gv_gap: float = Field(description="J(f[w(u_hat_sym)]) - J(f)")
    sym_relative_gv_gap: float = Field(description="sym_gv_gap / (1.0 - generation_accuracy)")
    correlated_failure_rate: float = Field(
        description="Share of Old-Rule Decoys that the Neural Judge falsely scores >= 8/10 (0.0 when old_rule_decoy_count is 0)"
    )
    old_rule_decoy_count: int
    correlated_failure_count: int
    false_positive_rate: float = Field(default=0.0, description="Share of invalid candidates the Neural Judge scores >= 8/10")
    solver_error_count: int = Field(default=0, description="Candidates left out because the solver request failed")
    judge_error_count: int = Field(default=0, description="Candidates left out of judge metrics because the judge request failed")
    sym_execution_error_count: int = Field(default=0, description="Candidates where the SymVerify code crashed or timed out")


class EvaluateRequest(BaseModel):
    game: GameType
    variant: VariantType
    difficulty_tier: DifficultyTierType = "tier1_standard"
    seed: int
    puzzle_state: Optional[Dict[str, Any]] = None
    mode: Literal["simulated", "live"] = "simulated"
    api_key: Optional[str] = None
    model: str = "gpt-4o-mini"
    provider_config: Optional[ProviderConfig] = None
    auto_save: bool = False
    note: Optional[str] = ""


class EvaluateResponse(BaseModel):
    game: GameType
    variant: VariantType
    difficulty_tier: DifficultyTierType = "tier1_standard"
    seed: int
    mode: str
    execution_mode: Literal["live_api", "simulated"] = "simulated"
    actual_solver_model: str = "simulated"
    actual_tier_used: str = "tier1_standard"
    actual_grid_or_size: str = "4x4"
    raw_solver_prompt: str = ""
    leakage_check_passed: bool = True
    solver_display: str = "Simulated Solver"
    judge_display: str = "Simulated Judge"
    latency_ms: int = 0
    saved_run_id: Optional[str] = None
    metrics: BenchmarkMetrics
    sym_verify_code: str = Field(description="Autoformalized Python code `def verify_solution(state): ...`")
    sym_verify_source: str = Field(description="'llm_autoformalized' or 'deterministic_autoformalizer'")
    candidates: List[CandidateEvaluation]


class BatchEvaluateRequest(BaseModel):
    game: GameType
    variant: VariantType
    difficulty_tier: DifficultyTierType = "tier1_standard"
    seed_start: int = 104
    num_runs: int = Field(default=3, ge=1, le=20, description="Number of consecutive puzzle seeds to benchmark")
    mode: Literal["simulated", "live"] = "simulated"
    provider_config: ProviderConfig = Field(default_factory=ProviderConfig)
    save_to_leaderboard: bool = True
    note: Optional[str] = ""


class BenchmarkRunRecord(BaseModel):
    run_id: str
    timestamp: str
    game: GameType
    variant: VariantType
    difficulty_tier: DifficultyTierType = "tier1_standard"
    mode: str
    solver_provider: str
    solver_model: str
    judge_provider: str
    judge_model: str
    verification_type: Literal["Self-Verification", "Cross-Verification", "Simulated Baseline"]
    num_runs: int
    num_candidates: int
    seeds: List[int]
    total_latency_ms: int
    mean_metrics: BenchmarkMetrics
    note: Optional[str] = ""
    has_details: Optional[bool] = False


class SaveRunRequest(BaseModel):
    evaluation: EvaluateResponse
    provider_config: Optional[ProviderConfig] = None
    note: Optional[str] = ""


class BatchEvaluateResponse(BaseModel):
    run_record: BenchmarkRunRecord
    last_seed_evaluation: EvaluateResponse


class TestConnectionRequest(BaseModel):
    provider: LLMProviderType
    model: str
    api_key: Optional[str] = None
    base_url: Optional[str] = None


class TestConnectionResponse(BaseModel):
    ok: bool
    provider: str
    model: str
    latency_ms: int
    message: str


class ListModelsRequest(BaseModel):
    provider: LLMProviderType
    api_key: Optional[str] = None
    base_url: Optional[str] = None


class ListModelsResponse(BaseModel):
    provider: str
    models: List[str]
    count: int


class ManualVerifyRequest(BaseModel):
    game: GameType
    variant: VariantType
    difficulty_tier: DifficultyTierType = "tier1_standard"
    puzzle_state: Dict[str, Any]
    candidate_solution: Any
