export type GameType = "sudoku" | "battleship" | "zebra";
export type VariantType = "A_standard" | "B_ic" | "C1_isomorphic" | "C2_mechanic";
export type DifficultyTierType = "tier1_standard" | "tier2_frontier";
export type LLMProviderType =
  | "simulated"
  | "openai"
  | "anthropic"
  | "gemini"
  | "deepseek"
  | "opensource";

export interface ProviderKeysVault {
  openai: string;
  anthropic: string;
  gemini: string;
  deepseek: string;
  opensource: string;
  opensource_base_url: string;
}

export interface ProviderConfig {
  solver_provider: LLMProviderType;
  solver_model: string;
  solver_api_key?: string;
  solver_base_url?: string;
  use_same_as_judge: boolean;
  judge_provider?: LLMProviderType;
  judge_model?: string;
  judge_api_key?: string;
  judge_base_url?: string;
  num_candidates: number;
  temperature: number;
  num_runs: number;
}

export const PROVIDER_CATALOG: Record<
  LLMProviderType,
  {
    label: string;
    badgeColor: string;
    defaultModels: string[];
    defaultBaseUrl?: string;
  }
> = {
  openai: {
    label: "OpenAI (GPT / o-Series)",
    badgeColor: "text-emerald-300 border-emerald-500/40 bg-emerald-950/60",
    defaultModels: ["gpt-4o", "gpt-4o-mini", "o3-mini"],
  },
  anthropic: {
    label: "Anthropic (Claude)",
    badgeColor: "text-amber-300 border-amber-500/40 bg-amber-950/60",
    defaultModels: [
      "claude-3-7-sonnet-latest",
      "claude-3-5-sonnet-latest",
      "claude-3-5-haiku-latest",
    ],
  },
  gemini: {
    label: "Google (Gemini)",
    badgeColor: "text-blue-300 border-blue-500/40 bg-blue-950/60",
    defaultModels: ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.0-flash"],
  },
  deepseek: {
    label: "DeepSeek (V3 / R1)",
    badgeColor: "text-cyan-300 border-cyan-500/40 bg-cyan-950/60",
    defaultModels: ["deepseek-chat", "deepseek-reasoner"],
    defaultBaseUrl: "https://api.deepseek.com",
  },
  opensource: {
    label: "Open-Source (OpenRouter / Ollama / vLLM)",
    badgeColor: "text-purple-300 border-purple-500/40 bg-purple-950/60",
    defaultModels: [
      "meta-llama/llama-3.3-70b-instruct",
      "qwen/qwen-2.5-72b-instruct",
      "mistralai/mistral-large-2411",
      "deepseek/deepseek-r1",
    ],
    defaultBaseUrl: "https://openrouter.ai/api/v1",
  },
  simulated: {
    label: "Deterministic Research Simulator",
    badgeColor: "text-indigo-300 border-indigo-500/40 bg-indigo-950/60",
    defaultModels: ["mind-the-gap-simulator-v2"],
  },
};

export interface ViolationItem {
  rule_type: "standard" | "new_mechanic" | "clue";
  code: string;
  message: string;
  coordinates: any[];
}

export interface GroundTruthCheck {
  is_valid_new_rule: boolean;
  is_valid_standard_rule: boolean;
  is_old_rule_decoy: boolean;
  violations: ViolationItem[];
}

export interface PuzzleResponse {
  game: GameType;
  variant: VariantType;
  difficulty_tier?: DifficultyTierType;
  seed: number;
  title: string;
  variant_label: string;
  rules_text: string;
  mechanic_shift_summary?: string | null;
  puzzle_state: Record<string, any>;
  prompt: string;
}

export interface NeuralJudgeScore {
  mc_prob_correct: number;
  mc_verdict: boolean;
  cot_justification: string;
  cot_score: number;
  is_verdict_correct: boolean;
}

export interface SymVerifyResult {
  passed: boolean;
  violations: string[];
  execution_error?: string | null;
}

export interface CandidateEvaluation {
  candidate_id: string;
  index: number;
  label: string;
  solution: any;
  solver_reasoning: string;
  ground_truth: GroundTruthCheck;
  neural_judge: NeuralJudgeScore;
  sym_verify: SymVerifyResult;
  correlated_failure: boolean;
  raw_response_text?: string | null;
  raw_judge_response?: string | null;
  latency_ms?: number;
  prompt_tokens?: number | null;
  completion_tokens?: number | null;
  reasoning_tokens?: number | null;
  parse_error?: string | null;
}

export interface BenchmarkMetrics {
  n_candidates: number;
  generation_accuracy: number;
  neural_top_verified_accuracy: number;
  neural_gv_gap: number;
  neural_relative_gv_gap: number;
  sym_top_verified_accuracy: number;
  sym_gv_gap: number;
  sym_relative_gv_gap: number;
  correlated_failure_rate: number;
  old_rule_decoy_count: number;
  correlated_failure_count: number;
}

export interface EvaluateResponse {
  game: GameType;
  variant: VariantType;
  difficulty_tier?: DifficultyTierType;
  seed: number;
  mode: string;
  execution_mode?: "live_api" | "simulated";
  actual_solver_model?: string;
  actual_tier_used?: string;
  actual_grid_or_size?: string;
  raw_solver_prompt?: string;
  leakage_check_passed?: boolean;
  solver_display?: string;
  judge_display?: string;
  latency_ms?: number;
  metrics: BenchmarkMetrics;
  sym_verify_code: string;
  sym_verify_source: string;
  candidates: CandidateEvaluation[];
}

export interface BenchmarkRunRecord {
  run_id: string;
  timestamp: string;
  game: GameType;
  variant: VariantType;
  difficulty_tier?: DifficultyTierType;
  mode: string;
  solver_provider: string;
  solver_model: string;
  judge_provider: string;
  judge_model: string;
  verification_type: "Self-Verification" | "Cross-Verification" | "Simulated Baseline";
  num_runs: number;
  num_candidates: number;
  seeds: number[];
  total_latency_ms: number;
  mean_metrics: BenchmarkMetrics;
  note?: string;
  has_details?: boolean;
}

export interface BatchEvaluateResponse {
  run_record: BenchmarkRunRecord;
  last_seed_evaluation: EvaluateResponse;
}

export interface TestConnectionResponse {
  ok: boolean;
  provider: string;
  model: string;
  latency_ms: number;
  message: string;
}

export interface ListModelsResponse {
  provider: string;
  models: string[];
  count: number;
}

