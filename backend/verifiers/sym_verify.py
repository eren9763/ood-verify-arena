import copy
from typing import Any, Dict, List, Optional, Tuple

from engines import BattleshipEngine, SudokuEngine, ZebraEngine
from sandbox_exec import DEFAULT_TIMEOUT_S, run_verifier_batch_isolated, run_verifier_inline
from verifiers.llm_router import MultiProviderLLMRouter, add_usage, strip_reasoning_and_fences

_SYM_ENGINES = {
    "sudoku": SudokuEngine(),
    "battleship": BattleshipEngine(),
    "zebra": ZebraEngine(),
}


class SymbolicVerifier:
    """
    Symbolic Verification (Autoformalization) Engine supporting Tier 1 & Tier 2 Frontier rules:
      - Sudoku: 4x4, 6x6, 9x9 + Tier 1 Forbidden {1,2} Row Adjacency + Tier 2 Anti-Knight
      - Battleship: 6x6 & 8x8 + Planar Diagonal Relay + Tier 2 Toroidal Wrap-Around Sea
      - ZebraLogic: 4x3 & 6x5 + houses in a circle (House N and House 1 are neighbours)
    """

    def __init__(
        self,
        provider: str = "openai",
        model: str = "gpt-4o-mini",
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        pass_givens: bool = False,
    ):
        # pass_givens: the code is called as verify_solution(state, puzzle), where `puzzle` holds the
        # given data from the prompt (see `public_inputs`), so the model does not copy it by hand.
        self.pass_givens = pass_givens
        self.provider = provider
        self.model = model
        self.api_key = api_key
        self.base_url = base_url
        self.router = MultiProviderLLMRouter()
        # Tokens and cost of the last request that wrote code (None before the first one).
        self.last_usage: Optional[Dict[str, Any]] = None
        # Code written by `_synthesize_deterministic` is ours, so it can run in-process.
        self._trusted_codes: set = set()

    @staticmethod
    def _build_negative_test_candidate(puzzle_state: Dict[str, Any]) -> Any:
        """
        Builds a valid-uniqueness permutation that violates the puzzle's specific clues/targets,
        used to reject defective LLM verifiers that only check category uniqueness!
        """
        game = puzzle_state["game"]
        sol = copy.deepcopy(puzzle_state["solution"])
        if game == "zebra" and isinstance(sol, list) and len(sol) >= 2:
            rotated = sol[1:] + [sol[0]]
            for idx, h_obj in enumerate(rotated):
                h_obj["house"] = idx + 1
            return rotated
        if game == "sudoku" and isinstance(sol, list) and len(sol) >= 2:
            return [sol[1], sol[0]] + sol[2:]
        if game == "battleship":
            sz = puzzle_state.get("size", 6)
            return [[0 for _ in range(sz)] for _ in range(sz)]
        return None

    def synthesize_verifier_code(
        self, puzzle_state: Dict[str, Any], mode: str = "simulated"
    ) -> Tuple[str, str]:
        """
        Live mode: returns the LLM-written verifier as-is. It is never checked against the answer
        key and never replaced by the hand-written verifier, so a bad formalization counts as a
        SymVerify failure. Use `diagnose_verifier` (analysis only) to measure formalization errors.

        Simulated mode (UI demo only): returns the hand-written verifier.
        """
        if mode != "live":
            code = self._synthesize_deterministic(puzzle_state)
            self._trusted_codes.add(code)
            return code, "deterministic_autoformalizer"

        try:
            code = self._synthesize_live_llm(puzzle_state)
        except Exception as exc:
            reason = f"{type(exc).__name__}: {exc}".replace("\n", " ")[:300]
            return (
                f"# SymVerify synthesis failed: {reason}\n",
                f"llm_synthesis_failed ({self.provider}/{self.model})",
            )
        return code, f"llm_autoformalized ({self.provider}/{self.model})"

    def diagnose_verifier(self, code_str: str, puzzle_state: Dict[str, Any]) -> Dict[str, Any]:
        """
        ANALYSIS ONLY. Checks the verifier against the answer key to measure formalization errors
        (Lam et al.-style translation bottleneck). Never use this to choose or repair a verifier.
        """
        decoy = puzzle_state.get("old_rule_decoy_solution")
        probes = [puzzle_state["solution"], self._build_negative_test_candidate(puzzle_state)]
        if decoy is not None:
            probes.append(decoy)
        res = self.execute_verifier_batch(code_str, probes)
        pos, neg = res[0], res[1]
        decoy_res = res[2] if decoy is not None else None
        return {
            "accepts_reference_solution": pos["execution_error"] is None and pos["passed"],
            "rejects_negative_probe": neg["execution_error"] is None and not neg["passed"],
            "rejects_old_rule_decoy": (
                None if decoy_res is None
                else decoy_res["execution_error"] is None and not decoy_res["passed"]
            ),
            "execution_error": pos["execution_error"] or neg["execution_error"]
            or (decoy_res or {}).get("execution_error"),
        }

    # ------------------------------------------------------------------------------------------
    # Ablation 4: unit-test-filtered SymVerify.
    # The tests use only what the model is shown (the given cells, hints, targets and domains) and
    # the unlabeled candidates. They never look at the answer key or the candidate labels.
    # ------------------------------------------------------------------------------------------

    @staticmethod
    def public_inputs(puzzle_state: Dict[str, Any]) -> Dict[str, Any]:
        """The data the prompt already shows: given cells, targets, hints, domains. No rules, no answer."""
        game = puzzle_state["game"]
        if game == "sudoku":
            keys = ("size", "box_rows", "box_cols", "symbols", "initial_grid")
            return {k: copy.deepcopy(puzzle_state[k]) for k in keys}
        if game == "battleship":
            return {
                "size": puzzle_state["size"],
                "fleet": list(puzzle_state["fleet_spec"]),
                "row_targets": list(puzzle_state["row_targets"]),
                "col_targets": list(puzzle_state["col_targets"]),
                "hints": copy.deepcopy(puzzle_state.get("initial_hints")),
            }
        return {"num_houses": puzzle_state["num_houses"], "domains": copy.deepcopy(puzzle_state["domains"])}

    @staticmethod
    def _puzzle_arg_doc(puzzle_state: Dict[str, Any]) -> str:
        game = puzzle_state["game"]
        if game == "sudoku":
            return ("`puzzle` is a dict with keys 'size', 'box_rows', 'box_cols', 'symbols' and 'initial_grid' "
                    "(the starting grid as a 2D list; None marks an empty cell).")
        if game == "battleship":
            return ("`puzzle` is a dict with keys 'size', 'fleet' (list of ship lengths), 'row_targets', "
                    "'col_targets' and 'hints' (2D list; None = not revealed, 1 = ship, 0 = water).")
        return ("`puzzle` is a dict with keys 'num_houses' and 'domains' (attribute name -> list of its values). "
                "The numbered clues are not in `puzzle`; write them into your code.")

    @staticmethod
    def _trivial_probe(puzzle_state: Dict[str, Any]) -> Tuple[str, Any]:
        """A board that is invalid by construction and must be rejected."""
        game = puzzle_state["game"]
        if game == "sudoku":
            s0 = puzzle_state["symbols"][0]
            board = [[s0 if v is None else v for v in row] for row in puzzle_state["initial_grid"]]
            return f"the starting grid with every empty cell filled with {s0!r}", board
        if game == "battleship":
            sz = puzzle_state["size"]
            return "an all-water board (all 0s), which misses every row and column target", [
                [0] * sz for _ in range(sz)
            ]
        attrs = list(puzzle_state["domains"].keys())
        board = [
            {"house": i + 1, **{a: puzzle_state["domains"][a][0] for a in attrs}}
            for i in range(puzzle_state["num_houses"])
        ]
        return "an assignment where every house has the same value for every attribute", board

    @staticmethod
    def _clue_break(puzzle_state: Dict[str, Any], sol: Any) -> Optional[Tuple[str, Any]]:
        """
        Copy of a candidate with one given fact broken (a given cell, a revealed hint, or the
        'each value exactly once' rule). If the verifier accepted `sol`, it must reject this copy.
        """
        game = puzzle_state["game"]
        try:
            board = copy.deepcopy(sol)
            if game == "sudoku":
                syms = puzzle_state["symbols"]
                for r, row in enumerate(puzzle_state["initial_grid"]):
                    for c, v in enumerate(row):
                        if v is not None:
                            w = syms[(syms.index(v) + 1) % len(syms)]
                            board[r][c] = w
                            return (
                                f"the given cell (row {r + 1}, col {c + 1}) changed from {v!r} to {w!r}",
                                board,
                            )
                return None
            if game == "battleship":
                for r, row in enumerate(puzzle_state.get("initial_hints") or []):
                    for c, v in enumerate(row):
                        if v is not None:
                            board[r][c] = 1 - int(v)
                            return (
                                f"the revealed hint at (row {r + 1}, col {c + 1}) flipped from {v} to {1 - int(v)}",
                                board,
                            )
                board[0][0] = 1 - int(board[0][0])
                return "cell (row 1, col 1) flipped, which breaks the row 1 and column 1 targets", board
            attr = list(puzzle_state["domains"].keys())[0]
            board[1][attr] = board[0][attr]
            return f"House 2's {attr} set to House 1's {attr} ({board[0][attr]!r}), so a value is used twice", board
        except Exception:
            return None

    def unit_test_verifier(
        self, code_str: str, puzzle_state: Dict[str, Any], candidate_solutions: List[Any]
    ) -> List[str]:
        """Returns the failed checks (empty list = all passed). Uses no answer key and no labels."""
        failures: List[str] = []
        sols = [s for s in candidate_solutions if s is not None]
        probe_desc, probe = self._trivial_probe(puzzle_state)
        res = self.execute_verifier_batch(code_str, sols + [probe], puzzle_state=puzzle_state)
        errors = sorted({r["execution_error"] for r in res if r["execution_error"]})
        for e in errors[:2]:
            failures.append(f"Your function raised an error or did not run: {e}")
        if errors:
            return failures
        if res[-1]["passed"]:
            failures.append(f"It accepted {probe_desc}. That board is invalid and must be rejected.")
        breaks = []
        for sol, r in zip(sols, res[:-1]):
            if r["passed"]:
                b = self._clue_break(puzzle_state, sol)
                if b is not None:
                    breaks.append(b)
        if breaks:
            bres = self.execute_verifier_batch(code_str, [b for _, b in breaks], puzzle_state=puzzle_state)
            for (desc, _), r in zip(breaks, bres):
                if r["execution_error"]:
                    failures.append(f"Your function raised an error: {r['execution_error']}")
                    break
                if r["passed"]:
                    failures.append(
                        f"It accepted a copy of a board it had accepted, with {desc}. "
                        "That copy breaks a given fact and must be rejected."
                    )
                    break
        return failures

    def synthesize_with_unit_tests(
        self, puzzle_state: Dict[str, Any], candidate_solutions: List[Any], max_attempts: int = 3
    ) -> Dict[str, Any]:
        """
        Writes the verifier, runs the unit tests, and asks the model to fix the code (showing it
        the failed checks) until the tests pass or `max_attempts` is reached. The first attempt is
        the raw verifier of Ablation 4; the returned `final_code` is the filtered one.
        """
        attempts: List[Dict[str, Any]] = []
        feedback: Optional[str] = None
        previous: Optional[str] = None
        for _ in range(max_attempts):
            self.last_usage = None
            try:
                code = self._synthesize_live_llm(puzzle_state, feedback=feedback, previous_code=previous)
                source = f"llm_autoformalized ({self.provider}/{self.model})"
            except Exception as exc:
                reason = f"{type(exc).__name__}: {exc}".replace("\n", " ")[:300]
                code = f"# SymVerify synthesis failed: {reason}\n"
                source = f"llm_synthesis_failed ({self.provider}/{self.model})"
                failures = [f"synthesis failed: {reason}"]
            else:
                failures = self.unit_test_verifier(code, puzzle_state, candidate_solutions)
            attempts.append({"code": code, "source": source, "failures": failures, "usage": self.last_usage})
            if not failures:
                break
            if source.startswith("llm_autoformalized"):
                feedback, previous = "\n".join(f"- {f}" for f in failures), code
        final = next((a for a in attempts if not a["failures"]), attempts[-1])
        return {
            "attempts": attempts,
            "final_code": final["code"],
            "final_attempt": attempts.index(final) + 1,
            "tests_passed": not final["failures"],
        }

    def _synthesize_live_llm(
        self,
        puzzle_state: Dict[str, Any],
        feedback: Optional[str] = None,
        previous_code: Optional[str] = None,
    ) -> str:
        tier = puzzle_state.get("difficulty_tier", "tier1_standard")
        game = puzzle_state["game"]
        token_budget = 4096 if tier == "tier2_frontier" else 2048
        engine = _SYM_ENGINES.get(game)
        full_problem_prompt = engine.to_prompt(puzzle_state) if engine is not None else puzzle_state["rules_text"]

        if game == "sudoku":
            sz = puzzle_state["size"]
            syms = puzzle_state["symbols"]
            schema_example = f"{sz}x{sz} 2D list where each cell is one of {syms}"
        elif game == "battleship":
            sz = puzzle_state["size"]
            schema_example = f"{sz}x{sz} 2D list of integers 0 and 1"
        else:
            nh = puzzle_state.get("num_houses", 4)
            dkeys = ["house"] + list(puzzle_state["domains"].keys())
            schema_example = f"list of {nh} dicts (ordered house 1..{nh}) each having keys {dkeys}"

        signature = (
            "def verify_solution(state, puzzle) -> tuple[bool, list[str]]:" if self.pass_givens
            else "def verify_solution(state) -> tuple[bool, list[str]]:"
        )
        system_prompt = (
            "You are an expert Python formal verification engineer. "
            f"Write a standalone Python function `{signature}` "
            "that verifies a candidate solution against ALL rules, ALL initial clues/targets, AND ALL numbered clues, "
            "returning `(is_valid, violations_list)`. "
            "Use only these Python built-ins: abs, all, any, bool, dict, divmod, enumerate, filter, float, "
            "frozenset, int, isinstance, iter, len, list, map, max, min, next, range, repr, reversed, round, "
            "set, sorted, str, sum, tuple, zip. "
            "Do not import any modules. Return ONLY valid Python code."
        )
        user_prompt = (
            f"{full_problem_prompt}\n\n"
            f"Candidate State Schema (NO ground truth given): {schema_example}\n"
        )
        if self.pass_givens:
            user_prompt += (
                f"{self._puzzle_arg_doc(puzzle_state)} Read the given data from `puzzle` "
                "instead of copying it into your code.\n"
            )
        user_prompt += (
            f"Write `{signature}` checking EVERY SINGLE clue, target, hint, and mechanic shift."
        )
        if feedback and previous_code:
            user_prompt += (
                "\n\nYour previous verifier was:\n```python\n"
                f"{previous_code}\n```\n"
                "It failed these automatic checks:\n"
                f"{feedback}\n"
                "Fix it and return the complete corrected function."
            )
        tel = self.router.complete_with_telemetry(
            provider=self.provider,
            model=self.model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            api_key=self.api_key,
            base_url=self.base_url,
            temperature=0.0,
            max_tokens=token_budget,
        )
        self.last_usage = add_usage(None, tel)
        return strip_reasoning_and_fences(tel["content"])

    def _synthesize_deterministic(self, puzzle_state: Dict[str, Any]) -> str:
        game = puzzle_state["game"]
        variant = puzzle_state["variant"]
        tier = puzzle_state.get("difficulty_tier", "tier1_standard")

        if game == "sudoku":
            size = puzzle_state["size"]
            box_r = puzzle_state["box_rows"]
            box_c = puzzle_state["box_cols"]
            symbols_repr = repr(puzzle_state["symbols"])
            clues_repr = repr(puzzle_state["initial_grid"])
            is_c2 = variant == "C2_mechanic"

            code = f'''def verify_solution(state) -> tuple[bool, list[str]]:
    """
    Autoformalized Symbolic Verifier for {puzzle_state["title"]}
    Tier: {tier} | Variant: {variant}
    Rules: {puzzle_state["rules_text"]}
    """
    violations: list[str] = []
    size = {size}
    box_r, box_c = {box_r}, {box_c}
    allowed_symbols = set({symbols_repr})
    initial_clues = {clues_repr}

    if not isinstance(state, list) or len(state) != size:
        return False, ["Invalid grid dimensions"]

    # 1. Verify given clues and symbol alphabet
    for r in range(size):
        if not isinstance(state[r], list) or len(state[r]) != size:
            return False, [f"Invalid row length at row {{r+1}}"]
        for c in range(size):
            val = state[r][c]
            if val not in allowed_symbols:
                violations.append(f"Invalid symbol at ({{r+1}}, {{c+1}}): {{val}}")
            if initial_clues[r][c] is not None and val != initial_clues[r][c]:
                violations.append(f"Clue overwritten at ({{r+1}}, {{c+1}}): expected {{initial_clues[r][c]}}, got {{val}}")

    # 2. Verify Row and Column uniqueness
    for i in range(size):
        row_vals = [state[i][c] for c in range(size)]
        if len(set(row_vals)) != size:
            violations.append(f"Row {{i+1}} contains duplicate symbols")
        col_vals = [state[r][i] for r in range(size)]
        if len(set(col_vals)) != size:
            violations.append(f"Col {{i+1}} contains duplicate symbols")

    # 3. Verify {box_r}x{box_c} Sub-box uniqueness
    for br in range(0, size, box_r):
        for bc in range(0, size, box_c):
            box_vals = [
                state[br + dr][bc + dc]
                for dr in range(box_r)
                for dc in range(box_c)
            ]
            if len(set(box_vals)) != size:
                violations.append(f"Box at ({{br+1}}, {{bc+1}}) has duplicate symbols")
'''
            if is_c2 and tier == "tier2_frontier":
                code += '''
    # 4. Tier 2 C2 Mechanic Shift: 9x9 Chess Anti-Knight Constraint
    for r in range(size):
        for c in range(size):
            val = state[r][c]
            for dr, dc in [(1, 2), (2, 1), (1, -2), (2, -1)]:
                nr, nc = r + dr, c + dc
                if 0 <= nr < size and 0 <= nc < size and state[nr][nc] == val:
                    violations.append(
                        f"C2 Anti-Knight Violation: '{val}' at ({r+1},{c+1}) and ({nr+1},{nc+1})"
                    )
'''
            elif is_c2 and tier == "tier2_diagonal":
                code += '''
    # 4. C2 Mechanic Shift: 9x9 Chess Anti-King Constraint
    for r in range(size - 1):
        for c in range(size):
            for nc in (c - 1, c + 1):
                if 0 <= nc < size and state[r][c] == state[r + 1][nc]:
                    violations.append(
                        f"C2 Anti-King Violation: '{state[r][c]}' at ({r+1},{c+1}) and ({r+2},{nc+1})"
                    )
'''
            elif is_c2:
                code += '''
    # 4. Tier 1 C2 Mechanic Shift: Forbidden Horizontal {1, 2} Adjacency
    for r in range(size):
        for c in range(size - 1):
            a, b = state[r][c], state[r][c + 1]
            if a in (1, 2) and b in (1, 2) and a != b:
                violations.append(
                    f"C2 Forbidden Adjacency at Row {r+1}, Cols ({c+1},{c+2}): {a} and {b} cannot touch horizontally"
                )
'''
            code += "\n    return len(violations) == 0, violations\n"
            return code

        elif game == "battleship":
            size = puzzle_state["size"]
            row_targets_repr = repr(puzzle_state["row_targets"])
            col_targets_repr = repr(puzzle_state["col_targets"])
            hints_repr = repr(puzzle_state["initial_hints"])
            fleet_repr = repr(puzzle_state["fleet_spec"])
            is_c2 = variant == "C2_mechanic"
            is_toroidal = bool(puzzle_state.get("toroidal", tier == "tier2_frontier" and is_c2))

            code = f'''def verify_solution(state) -> tuple[bool, list[str]]:
    """
    Autoformalized Symbolic Verifier for {puzzle_state["title"]}
    Tier: {tier} | Variant: {variant}
    Rules: {puzzle_state["rules_text"]}
    """
    violations: list[str] = []
    size = {size}
    row_targets = {row_targets_repr}
    col_targets = {col_targets_repr}
    initial_hints = {hints_repr}
    expected_fleet = {fleet_repr}

    if not isinstance(state, list) or len(state) != size:
        return False, ["Invalid grid dimensions"]

    # 1. Check initial hints & row/column segment sums
    for r in range(size):
        if not isinstance(state[r], list) or len(state[r]) != size:
            return False, [f"Invalid row length at row {{r+1}}"]
        for c in range(size):
            if initial_hints[r][c] is not None and state[r][c] != initial_hints[r][c]:
                violations.append(f"Hint mismatch at ({{r+1}}, {{c+1}})")
        if sum(state[r]) != row_targets[r]:
            violations.append(f"Row {{r+1}} count {{sum(state[r])}} != target {{row_targets[r]}}")

    for c in range(size):
        col_sum = sum(state[r][c] for r in range(size))
        if col_sum != col_targets[c]:
            violations.append(f"Col {{c+1}} count {{col_sum}} != target {{col_targets[c]}}")

    # 2. Extract planar orthogonal ship components
    visited = set()
    ships = []
    for r in range(size):
        for c in range(size):
            if state[r][c] == 1 and (r, c) not in visited:
                comp = []
                queue = [(r, c)]
                visited.add((r, c))
                while queue:
                    cr, cc = queue.pop(0)
                    comp.append((cr, cc))
                    for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                        nr, nc = cr + dr, cc + dc
                        if 0 <= nr < size and 0 <= nc < size and state[nr][nc] == 1 and (nr, nc) not in visited:
                            visited.add((nr, nc))
                            queue.append((nr, nc))
                rows = {{pt[0] for pt in comp}}
                cols = {{pt[1] for pt in comp}}
                if len(rows) > 1 and len(cols) > 1:
                    violations.append(f"Orthogonal ship collision at {{comp}}")
                ships.append(comp)

    fleet_sizes = sorted([len(s) for s in ships], reverse=True)
    if fleet_sizes != expected_fleet:
        violations.append(f"Fleet sizes {{fleet_sizes}} != required {{expected_fleet}}")

    cell_to_ship = {{pt: idx for idx, comp in enumerate(ships) for pt in comp}}
'''
            if is_c2 and is_toroidal:
                code += '''
    # 3. Standard 8-Neighbor Isolation: Diagonal contacts strictly forbidden
    for (r, c), idx in cell_to_ship.items():
        for dr, dc in [(-1, -1), (-1, 1), (1, -1), (1, 1)]:
            nr, nc = r + dr, c + dc
            if 0 <= nr < size and 0 <= nc < size:
                other = cell_to_ship.get((nr, nc))
                if other is not None and other > idx:
                    violations.append(f"Standard 8-neighbor violation between ({r+1},{c+1}) and ({nr+1},{nc+1})")

    # 4. Tier 2 C2: wrap-around sea. Ship cells may not touch across the wrapped edges either.
    for (r, c) in cell_to_ship:
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                pr, pc = r + dr, c + dc
                nr, nc = pr % size, pc % size
                if (pr, pc) != (nr, nc) and (nr, nc) in cell_to_ship and (r, c) < (nr, nc):
                    violations.append(f"C2 wrap-around contact between ({r+1},{c+1}) and ({nr+1},{nc+1})")
'''
            elif is_c2:
                code += '''
    # 3. Tier 1 C2 Mechanic Shift: Planar Diagonal Contact Allowed & Required
    diagonal_contacts = set()
    for (r, c), idx in cell_to_ship.items():
        for dr, dc in [(-1, -1), (-1, 1), (1, -1), (1, 1)]:
            nr, nc = r + dr, c + dc
            if 0 <= nr < size and 0 <= nc < size:
                other = cell_to_ship.get((nr, nc))
                if other is not None and other != idx:
                    diagonal_contacts.add(tuple(sorted([idx, other])))
    for r in range(size):
        if sum(state[r]) == 0:
            violations.append(f"C2 Empty Row Violation at Row {r+1}")
    if len(diagonal_contacts) == 0:
        violations.append("C2 Missing Diagonal Relay: Zero diagonal ship contacts found")
'''
            else:
                code += '''
    # 3. Standard 8-Neighbor Isolation: Diagonal contacts strictly forbidden
    for (r, c), idx in cell_to_ship.items():
        for dr, dc in [(-1, -1), (-1, 1), (1, -1), (1, 1)]:
            nr, nc = r + dr, c + dc
            if 0 <= nr < size and 0 <= nc < size:
                other = cell_to_ship.get((nr, nc))
                if other is not None and other > idx:
                    violations.append(f"Standard 8-neighbor violation between ({r+1},{c+1}) and ({nr+1},{nc+1})")
'''
            code += "\n    return len(violations) == 0, violations\n"
            return code

        else:  # zebra
            num_houses = int(puzzle_state.get("num_houses", 4))
            clues_list = puzzle_state.get("clues") or []
            assert len(clues_list) >= 6, f"Zebra SymVerify requires >= 6 clues, got {len(clues_list)}"
            domains_repr = repr(puzzle_state["domains"])
            clues_repr = repr(clues_list)
            is_c2 = variant == "C2_mechanic"

            code = f'''def verify_solution(state) -> tuple[bool, list[str]]:
    """
    Autoformalized Symbolic Verifier for {puzzle_state["title"]}
    Tier: {tier} ({num_houses} Houses) | Variant: {variant}
    Rules: {puzzle_state["rules_text"]}
    """
    violations: list[str] = []
    num_houses = {num_houses}
    domains = {domains_repr}
    clues = {clues_repr}

    if not isinstance(state, list) or len(state) != num_houses:
        return False, [f"Expected {{num_houses}} house dicts"]

    # 1. Verify bijection across all attributes
    for attr, allowed in domains.items():
        vals = [h.get(attr) for h in state if isinstance(h, dict)]
        if set(vals) != set(allowed) or len(vals) != num_houses:
            violations.append(f"Attribute {{attr}} is not a valid permutation of {{allowed}}")

    def pos_of(attr: str, val: str) -> int:
        for idx, h in enumerate(state):
            if isinstance(h, dict) and h.get(attr) == val:
                return idx + 1
        return -1

    # 2. Verify EVERY SINGLE Logical & Geometric Clue in clues (1..{len(clues_list)})
    for c in clues:
        cid = c["id"]
        ctype = c["type"]
        p = c["params"]
        if ctype == "at_house":
            actual = state[p["house"] - 1].get(p["attr"])
            if actual != p["val"]:
                violations.append(f"Clue {{cid}} violated: House {{p['house']}} {{p['attr']}} == '{{actual}}' != '{{p['val']}}'")
        elif ctype == "not_at_house":
            actual = state[p["house"] - 1].get(p["attr"])
            if actual == p["val"]:
                violations.append(f"Clue {{cid}} violated: House {{p['house']}} {{p['attr']}} cannot be '{{p['val']}}'")
        elif ctype == "same_house":
            h1, h2 = pos_of(p["attr1"], p["val1"]), pos_of(p["attr2"], p["val2"])
            if h1 < 1 or h1 != h2:
                violations.append(f"Clue {{cid}} violated: {{p['val1']}} (H{{h1}}) != {{p['val2']}} (H{{h2}})")
        elif ctype == "same_house_triple":
            h1, h2, h3 = pos_of(p["attr1"], p["val1"]), pos_of(p["attr2"], p["val2"]), pos_of(p["attr3"], p["val3"])
            if h1 < 1 or not (h1 == h2 == h3):
                violations.append(f"Clue {{cid}} violated: {{p['val1']}} (H{{h1}}), {{p['val2']}} (H{{h2}}), {{p['val3']}} (H{{h3}}) not in same house")
        elif ctype == "not_same_house":
            h1, h2 = pos_of(p["attr1"], p["val1"]), pos_of(p["attr2"], p["val2"])
            if h1 >= 1 and h1 == h2:
                violations.append(f"Clue {{cid}} violated: {{p['val1']}} and {{p['val2']}} share House {{h1}}")
        elif ctype in ("imm_right", "two_right"):
            k = 1 if ctype == "imm_right" else 2
            hl, hr = pos_of(p["attr_left"], p["val_left"]), pos_of(p["attr_right"], p["val_right"])
            ok = {"(hl - 1 + k) % num_houses + 1 == hr" if is_c2 else "hr - hl == k"}
            if hl < 1 or hr < 1 or not ok:
                violations.append(f"Clue {{cid}} violated: {{p['val_right']}} (H{{hr}}) not {{k}} right of {{p['val_left']}} (H{{hl}})")
        elif ctype == "left_of_somewhere":
            h_l, h_r = pos_of(p["attr_left"], p["val_left"]), pos_of(p["attr_right"], p["val_right"])
            if h_l < 1 or h_r < 1 or not (h_l < h_r):
                violations.append(f"Clue {{cid}} violated: {{p['val_left']}} (H{{h_l}}) not left of {{p['val_right']}} (H{{h_r}})")
        elif ctype == "next_to":
            h_a, h_b = pos_of(p["attr1"], p["val1"]), pos_of(p["attr2"], p["val2"])
            is_adj = abs(h_a - h_b) == 1{ " or {h_a, h_b} == {1, num_houses}" if is_c2 else "" }
            if h_a < 1 or h_b < 1 or not is_adj:
                violations.append(f"Clue {{cid}} violated: {{p['val1']}} (H{{h_a}}) not next to {{p['val2']}} (H{{h_b}})")
        elif ctype == "not_next_to":
            h_a, h_b = pos_of(p["attr1"], p["val1"]), pos_of(p["attr2"], p["val2"])
            is_adj = abs(h_a - h_b) == 1{ " or {h_a, h_b} == {1, num_houses}" if is_c2 else "" }
            if is_adj:
                violations.append(f"Clue {{cid}} violated: {{p['val1']}} (H{{h_a}}) cannot be next to {{p['val2']}} (H{{h_b}})")
        elif ctype == "c2_wrap_right":
            a_last = p.get("attr_last") or p.get("attr_h4", "Color")
            v_last = p.get("val_last") or p.get("val_h4")
            a_first = p.get("attr_first") or p.get("attr_h1", "Pet")
            v_first = p.get("val_first") or p.get("val_h1")
            h_last, h_first = pos_of(a_last, v_last), pos_of(a_first, v_first)
            if h_last < 1 or (h_last % num_houses) + 1 != h_first:
                violations.append(f"Clue {{cid}} violated: right_of({{v_last}}@H{{h_last}}) != {{v_first}}@H{{h_first}}")
        elif ctype == "c2_wrap_left":
            h_first, h_last = pos_of(p["attr_first"], p["val_first"]), pos_of(p["attr_last"], p["val_last"])
            if h_first < 1 or ((h_first - 2) % num_houses) + 1 != h_last:
                violations.append(f"Clue {{cid}} violated: left_of({{p['val_first']}}@H{{h_first}}) != {{p['val_last']}}@H{{h_last}}")
        elif ctype == "c2_opposite":
            h_a, h_b = pos_of(p["attr1"], p["val1"]), pos_of(p["attr2"], p["val2"])
            if h_a < 1 or ((h_a - 1 + (num_houses // 2)) % num_houses) + 1 != h_b:
                violations.append(f"Clue {{cid}} violated: opposite({{p['val1']}}@H{{h_a}}) != {{p['val2']}}@H{{h_b}}")
        elif ctype == "c2_ccw_2":
            h_t, h_r = pos_of(p["attr_target"], p["val_target"]), pos_of(p["attr_ref"], p["val_ref"])
            if h_r < 1 or ((h_r - 1 - 2) % num_houses) + 1 != h_t:
                violations.append(f"Clue {{cid}} violated: ccw({{p['val_ref']}}@H{{h_r}}, 2) != {{p['val_target']}}@H{{h_t}}")
        else:
            violations.append(f"Clue {{cid}} violated: unsupported clue type {{ctype}}")

    return len(violations) == 0, violations
'''
            return code

    def execute_verifier(
        self, code_str: str, candidate_solution: Any, timeout_s: float = DEFAULT_TIMEOUT_S,
        puzzle_state: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return self.execute_verifier_batch(code_str, [candidate_solution], timeout_s, puzzle_state)[0]

    def execute_verifier_batch(
        self, code_str: str, solutions: List[Any], timeout_s: float = DEFAULT_TIMEOUT_S,
        puzzle_state: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Our own hand-written verifier runs in-process. LLM-written code runs in a child process
        with a per-candidate timeout so an infinite loop cannot hang the run. Candidates without
        a parseable solution are rejected without running any code.
        """
        results: List[Optional[Dict[str, Any]]] = [None] * len(solutions)
        to_run = [i for i, s in enumerate(solutions) if s is not None]
        for i, s in enumerate(solutions):
            if s is None:
                results[i] = {"passed": False, "violations": ["No parseable solution to verify"], "execution_error": None}
        if to_run:
            if self.pass_givens and puzzle_state is None:
                raise ValueError("pass_givens=True needs puzzle_state to build the `puzzle` argument")
            puzzle = self.public_inputs(puzzle_state) if self.pass_givens else None
            if code_str in self._trusted_codes:
                ran = [run_verifier_inline(code_str, solutions[i], puzzle) for i in to_run]
            else:
                ran = run_verifier_batch_isolated(
                    code_str, [solutions[i] for i in to_run], timeout_s, puzzle
                )
            for i, res in zip(to_run, ran):
                results[i] = res
        return results  # type: ignore[return-value]
