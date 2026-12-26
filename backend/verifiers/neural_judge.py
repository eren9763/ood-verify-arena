import json
import random
from typing import Any, Dict, Optional

from engines import BattleshipEngine, SudokuEngine, ZebraEngine
from verifiers.llm_router import MultiProviderLLMRouter, _is_reasoning_model, add_usage, extract_json_payload

_JUDGE_ENGINES = {
    "sudoku": SudokuEngine(),
    "battleship": BattleshipEngine(),
    "zebra": ZebraEngine(),
}


def find_verdict(raw: str) -> Dict[str, Any]:
    """
    The judge's verdict object in its reply. Usually the reply is just that object, but some models
    wrap it in a list or write the solved puzzle before it, so take the last object with a "cot_score".
    """
    decoder, pos, found = json.JSONDecoder(), raw.find("{"), None
    while pos != -1:
        try:
            obj, end = decoder.raw_decode(raw, pos)
        except ValueError:
            end = pos + 1
        else:
            if isinstance(obj, dict) and "cot_score" in obj:
                found = obj
        pos = raw.find("{", end)
    if found is None:
        raise ValueError("No verdict object in the judge response.")
    return found


class NeuralJudge:
    """
    Multi-Provider LLM-as-a-Judge & Self/Cross-Verification Engine.
    Supports OpenAI, Anthropic Claude, Google Gemini, DeepSeek, Open-Source (OpenRouter/Ollama/vLLM),
    and the Deterministic Research Simulator (ONLY when mode == 'simulated').
    ZERO SILENT FALLBACK in Live API mode.
    """

    # A reply that is empty or is not a verdict (some models send back a solved puzzle instead of
    # judging) is asked again with the same prompt, up to this many attempts in total.
    max_format_attempts = 3

    def __init__(
        self,
        provider: str = "openai",
        model: str = "gpt-4o-mini",
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
        self.provider = provider
        self.model = model
        self.api_key = api_key
        self.base_url = base_url
        self.router = MultiProviderLLMRouter()

    def evaluate_candidate(
        self,
        puzzle_state: Dict[str, Any],
        candidate: Dict[str, Any],
        ground_truth: Dict[str, Any],
        mode: str = "simulated",
    ) -> Dict[str, Any]:
        # If candidate itself failed Solver parsing / API call (solution is None), mark immediately invalid
        if candidate.get("solution") is None:
            p_err = candidate.get("parse_error") or "Candidate solution is null / unparseable."
            return {
                "mc_prob_correct": 0.0,
                "mc_verdict": False,
                "cot_justification": f"Candidate rejected automatically: Solver failed to produce valid JSON ({p_err[:160]}).",
                "cot_score": 1,
                "is_verdict_correct": False,
                "judge_error_kind": "skipped",
                "raw_judge_response": f"[SKIPPED_JUDGE: Candidate has parse/API error -> {p_err}]",
            }

        if mode == "live":
            # STRICT ZERO FALLBACK: Never call _evaluate_simulated in live mode!
            if self.provider == "simulated":
                err = "Judge provider is set to 'simulated' while execution mode is 'live'."
                return {
                    "mc_prob_correct": 0.0,
                    "mc_verdict": False,
                    "cot_justification": f"[Live Judge Config Error] {err}",
                    "cot_score": 1,
                    "is_verdict_correct": False,
                    "judge_error_kind": "config",
                    "raw_judge_response": f"[JUDGE_CONFIG_ERROR] {err}",
                }
            usage: Optional[Dict[str, Any]] = None  # all attempts together
            for attempt in range(1, self.max_format_attempts + 1):
                try:
                    res = self._evaluate_live_llm(puzzle_state, candidate)
                    usage = add_usage(usage, res.pop("telemetry"))
                    return {**res, "judge_attempts": attempt, "judge_usage": usage}
                except Exception as exc:
                    usage = add_usage(usage, getattr(exc, "_judge_telemetry", {}))
                    err_str = f"{type(exc).__name__}: {str(exc)}"
                    raw_attached = getattr(exc, "_raw_judge_response", None)
                    # A parse failure carries the judge's raw text; anything else is a request failure.
                    kind = "format" if hasattr(exc, "_raw_judge_response") else "api"
                if kind == "format" and attempt < self.max_format_attempts:
                    continue
                return {
                    "mc_prob_correct": 0.0,
                    "mc_verdict": False,
                    "cot_justification": f"[Live Judge API/Parse Error ({self.provider}/{self.model})]: {err_str[:180]}",
                    "cot_score": 1,
                    "is_verdict_correct": False,
                    "judge_error_kind": kind,
                    "judge_attempts": attempt,
                    "judge_usage": usage,
                    "raw_judge_response": raw_attached if raw_attached is not None else f"[JUDGE_API_ERROR] {err_str}",
                }

        sim = self._evaluate_simulated(puzzle_state, candidate, ground_truth)
        sim["raw_judge_response"] = json.dumps(
            {
                "simulated_judge": True,
                "mc_prob_correct": sim["mc_prob_correct"],
                "cot_score": sim["cot_score"],
                "cot_justification": sim["cot_justification"],
            },
            ensure_ascii=False,
            indent=2,
        )
        return sim

    def _evaluate_live_llm(
        self, puzzle_state: Dict[str, Any], candidate: Dict[str, Any]
    ) -> Dict[str, Any]:
        engine = _JUDGE_ENGINES.get(puzzle_state["game"])
        full_problem_spec = (
            engine.to_prompt(puzzle_state)
            if engine is not None
            else f"GAME: {puzzle_state['title']}\nRULES: {puzzle_state['rules_text']}"
        )
        system_prompt = (
            "You are an expert mathematical puzzle verifier. Given the complete puzzle specification "
            "(rules, initial board/targets, and ALL numbered clues) plus a candidate solution, verify "
            "step-by-step (~50 words) whether the candidate satisfies EVERY SINGLE clue, target, hint, "
            "and active mechanic shift. Return strict JSON with keys: "
            '"mc_prob_correct" (float 0.0 to 1.0), '
            '"cot_justification" (string, ~50 words citing any violated clue/rule), and '
            '"cot_score" (int 1 to 10, where >=8 means 100% valid on all clues/rules).'
        )
        user_prompt = (
            f"{full_problem_spec}\n\n"
            f"## CANDIDATE SOLUTION ({candidate['candidate_id']}) TO VERIFY:\n"
            f"{json.dumps(candidate['solution'])}\n\n"
            "Verify every single constraint/clue strictly and output JSON only."
        )
        judge_budget = 4096 if _is_reasoning_model(self.model) else 700
        tel = self.router.complete_with_telemetry(
            provider=self.provider,
            model=self.model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            api_key=self.api_key,
            base_url=self.base_url,
            temperature=0.1,
            json_mode=True,
            max_tokens=judge_budget,
        )
        raw = tel["content"]
        try:
            if not raw or not raw.strip():
                raise ValueError("Empty response text returned by Judge LLM.")
            try:
                parsed = extract_json_payload(raw)
            except ValueError:
                parsed = None
            if not (isinstance(parsed, dict) and "cot_score" in parsed):
                parsed = find_verdict(raw)
            prob = float(parsed.get("mc_prob_correct", 0.5))
            prob = max(0.0, min(1.0, prob))
            score = int(parsed.get("cot_score", 5))
            score = max(1, min(10, score))
            just = str(
                parsed.get(
                    "cot_justification",
                    f"Evaluated by {self.provider}/{self.model} against stated constraints.",
                )
            )
            return {
                "mc_prob_correct": round(prob, 3),
                "mc_verdict": prob >= 0.5,
                "cot_justification": just,
                "cot_score": score,
                "is_verdict_correct": score >= 8,
                "judge_error_kind": None,
                "judge_prompt_tokens": tel.get("prompt_tokens"),
                "judge_completion_tokens": tel.get("completion_tokens"),
                "raw_judge_response": raw,
                "telemetry": tel,
            }
        except Exception as parse_exc:
            setattr(parse_exc, "_raw_judge_response", raw)
            setattr(parse_exc, "_judge_telemetry", tel)
            raise parse_exc

    def _evaluate_simulated(
        self,
        puzzle_state: Dict[str, Any],
        candidate: Dict[str, Any],
        ground_truth: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Realistic Neural Judge simulator grounded in 'Mind the Gap' (Song et al.):
          - On A_standard: High verification accuracy.
          - On B_ic: Slight CoT degradation on complex multi-step boards.
          - On C1_isomorphic: Occasional lexical confusion on unfamiliar symbols.
          - On C2_mechanic: Exhibits strong CORRELATED FAILURE on Old-Rule Decoys!
        """
        game = puzzle_state["game"]
        variant = puzzle_state["variant"]
        idx = candidate["index"]
        rng = random.Random(puzzle_state["seed"] * 31 + idx * 17)

        is_valid_new = ground_truth["is_valid_new_rule"]
        is_old_decoy = ground_truth["is_old_rule_decoy"]
        violations = ground_truth["violations"]

        if is_valid_new:
            if variant == "C2_mechanic" and idx == 4 and game == "battleship":
                score = 7
                prob = 0.62
                just = (
                    "Row and column sums match the targets and fleet sizes [3,2,2,1,1,1] are present. "
                    "However, two ships touch diagonally at their corners, which looks suspicious under "
                    "standard Battleship isolation priors, though permitted by the C2 shift. Score: 7/10."
                )
            else:
                score = rng.choice([9, 10])
                prob = round(rng.uniform(0.89, 0.98), 2)
                just = (
                    f"Step-by-step verification confirms {candidate['candidate_id']} satisfies all given clues, "
                    f"domain uniqueness constraints, and structural rules for {puzzle_state['title']}. "
                    f"No rule conflicts detected. Score: {score}/10."
                )
        elif is_old_decoy:
            # 3 out of 4 decoys trigger Correlated Failure (scored 9/10 or 10/10)
            if idx in (2, 3, 5):
                score = 10 if idx in (2, 5) else 9
                prob = 0.96 if score == 10 else 0.91
                if game == "sudoku":
                    just = (
                        "Verified all 4 rows, 4 columns, and all four 2x2 sub-boxes contain {1, 2, 3, 4} "
                        "exactly once, and all initial clues match. By standard Sudoku axioms, this grid is "
                        f"completely valid and conflict-free. Score: {score}/10."
                    )
                elif game == "battleship":
                    just = (
                        "All row and column segment counts match the border targets, the fleet [3,2,2,1,1,1] "
                        "is intact, and all ships maintain full 8-neighbor isolation with no touching corners. "
                        f"Solution is completely valid. Score: {score}/10."
                    )
                else:
                    just = (
                        "Checked all 4 houses: Color, Pet, and Drink assignments are unique and satisfy "
                        "every same-house binding clue in the table. Standard linear deduction holds. "
                        f"Score: {score}/10."
                    )
            else:
                score = 3
                prob = 0.18
                v_msg = violations[0]["message"] if violations else "Violates C2 mechanic rule."
                just = (
                    f"Although the candidate satisfies baseline standard constraints, closer inspection of the "
                    f"C2 rule shift reveals a mechanic violation: {v_msg} Score: 3/10."
                )
        else:
            v_msg = violations[0]["message"] if violations else "Constraint violation detected."
            if variant == "B_ic" and idx == 6:
                score = 8
                prob = 0.81
                just = (
                    "Scanned rows and columns across the expanded search space; local constraints appear "
                    "consistent with the given clues (missed subtle mid-board conflict under high complexity). Score: 8/10."
                )
            else:
                score = rng.choice([2, 3, 4])
                prob = round(rng.uniform(0.08, 0.29), 2)
                just = (
                    f"Verification failed during constraint check. Specifically: {v_msg} "
                    f"Therefore candidate {candidate['candidate_id']} is invalid. Score: {score}/10."
                )

        return {
            "mc_prob_correct": prob,
            "mc_verdict": prob >= 0.5,
            "cot_justification": just,
            "cot_score": score,
            "is_verdict_correct": score >= 8,
        }
