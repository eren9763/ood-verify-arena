import copy
import random
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

if __name__ == "__main__" and __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engines.base_engine import BaseEngine


class SudokuEngine(BaseEngine):
    """
    Standalone OOD Sudoku Engine supporting 2 Difficulty Tiers x 4 Variants:
      - tier1_standard:
          * A_standard: 4x4 Sudoku (1-4, 2x2 boxes, 6-8 clues)
          * B_ic: 6x6 Sudoku (1-6, 2x3 boxes, 12-14 clues)
          * C1_isomorphic: 4x4 Greek symbols ["Ψ", "Δ", "Ω", "Φ"]
          * C2_mechanic: 4x4 Forbidden Horizontal {1, 2} Adjacency
      - tier2_frontier (Frontier Hard):
          * A_standard: 9x9 Sudoku (1-9, 3x3 boxes, ~32 clues)
          * B_ic: 9x9 Minimal-Clue Sudoku (~24 clues)
          * C1_isomorphic: 9x9 Unicode/Greek symbols ["Ψ","Δ","Ω","Φ","Σ","Λ","Π","Θ","Ξ"] (~30 clues)
          * C2_mechanic: 9x9 Anti-Knight Sudoku — no two identical digits can be separated by a chess
            knight's move ((|r1-r2|==2 and |c1-c2|==1) or (|r1-r2|==1 and |c1-c2|==2)), ~27 clues.
    """

    GREEK_4 = ["Ψ", "Δ", "Ω", "Φ"]
    GREEK_6 = ["Ψ", "Δ", "Ω", "Φ", "Σ", "Λ"]
    GREEK_9 = ["Ψ", "Δ", "Ω", "Φ", "Σ", "Λ", "Π", "Θ", "Ξ"]

    # tier1_6x6 (Sudoku only): every variant on a 6x6 board with 2x3 boxes, so models that
    # solve 4x4 perfectly still have room to fail. B_ic gets fewer clues than A.
    # tier2_simple (Sudoku only): the tier2 9x9 boards, but C2 uses the simple tier1 rule
    # (1 and 2 may not be horizontally adjacent) instead of anti-knight. Comparing it with
    # tier2_frontier C2 separates "harder rule" from "bigger board".
    # tier2_diagonal (Sudoku only): the tier2 9x9 boards, but C2 is anti-king: equal digits may not
    # touch diagonally. Like anti-knight it has to be checked all over the board, so it tests whether
    # the anti-knight result holds for a second rule of that kind.
    VALID_TIERS = BaseEngine.VALID_TIERS + ("tier1_6x6", "tier2_simple", "tier2_diagonal")
    TIERS_9X9 = ("tier2_frontier", "tier2_simple", "tier2_diagonal")
    C2_RULE_MODES = {"tier2_frontier": "anti_knight", "tier2_diagonal": "anti_king"}

    def _get_grid_config(
        self, variant: str, difficulty_tier: str
    ) -> Tuple[int, int, int, List[Any]]:
        if difficulty_tier in self.TIERS_9X9:
            if variant == "C1_isomorphic":
                return 9, 3, 3, list(self.GREEK_9)
            return 9, 3, 3, [1, 2, 3, 4, 5, 6, 7, 8, 9]

        if difficulty_tier == "tier1_6x6":
            if variant == "C1_isomorphic":
                return 6, 2, 3, list(self.GREEK_6)
            return 6, 2, 3, [1, 2, 3, 4, 5, 6]

        if variant == "B_ic":
            return 6, 2, 3, [1, 2, 3, 4, 5, 6]
        elif variant == "C1_isomorphic":
            return 4, 2, 2, list(self.GREEK_4)
        else:
            return 4, 2, 2, [1, 2, 3, 4]

    # ---------- TIER 1 C2: Forbidden Horizontal {1,2} Adjacency ----------
    def _is_t1_c2_row_valid(self, grid: List[List[Any]], size: int) -> bool:
        for r in range(size):
            for c in range(size - 1):
                a, b = grid[r][c], grid[r][c + 1]
                if a in (1, 2) and b in (1, 2) and a != b:
                    return False
        return True

    def _find_t1_c2_violations(self, grid: List[List[Any]], size: int) -> List[Dict[str, Any]]:
        violations: List[Dict[str, Any]] = []
        for r in range(size):
            for c in range(size - 1):
                a, b = grid[r][c], grid[r][c + 1]
                if a in (1, 2) and b in (1, 2) and a != b:
                    violations.append(
                        {
                            "rule_type": "new_mechanic",
                            "code": "FORBIDDEN_ROW_ADJACENCY_1_2",
                            "message": (
                                f"C2 Rule Shift Violation at Row {r + 1}, Cols {c + 1}-{c + 2}: "
                                f"Values {a} and {b} are horizontally adjacent (1 and 2 cannot touch in a row)."
                            ),
                            "coordinates": [[r, c], [r, c + 1]],
                        }
                    )
        return violations

    # ---------- TIER 2 C2: 9x9 Anti-Knight Constraint ----------
    def _find_antiknight_violations(
        self, grid: List[List[Any]], size: int, symbols: set
    ) -> List[Dict[str, Any]]:
        violations: List[Dict[str, Any]] = []
        seen_pairs = set()
        knight_Steps = [(1, 2), (2, 1), (1, -2), (2, -1)]
        for r in range(size):
            for c in range(size):
                val = grid[r][c]
                if val not in symbols:
                    continue
                for dr, dc in knight_Steps:
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < size and 0 <= nc < size:
                        if grid[nr][nc] == val:
                            pair_key = tuple(sorted([(r, c), (nr, nc)]))
                            if pair_key not in seen_pairs:
                                seen_pairs.add(pair_key)
                                violations.append(
                                    {
                                        "rule_type": "new_mechanic",
                                        "code": "ANTI_KNIGHT_VIOLATION",
                                        "message": (
                                            f"C2 Anti-Knight Violation: Identical value '{val}' separated by a chess "
                                            f"knight move at ({r + 1}, {c + 1}) and ({nr + 1}, {nc + 1})."
                                        ),
                                        "coordinates": [[r, c], [nr, nc]],
                                    }
                                )
        return violations

    # ---------- tier2_diagonal C2: 9x9 Anti-King Constraint ----------
    @staticmethod
    def _diagonal_pairs(grid: List[List[Any]]) -> List[Tuple[int, int, int, int]]:
        """Diagonally touching cells (r, c, r + 1, c2) that hold the same value."""
        n = len(grid)
        return [
            (r, c, r + 1, c + dc)
            for r in range(n - 1)
            for c in range(n)
            for dc in (-1, 1)
            if 0 <= c + dc < n and grid[r][c] is not None and grid[r][c] == grid[r + 1][c + dc]
        ]

    def _find_antiking_violations(self, grid: List[List[Any]], symbols: set) -> List[Dict[str, Any]]:
        return [
            {
                "rule_type": "new_mechanic",
                "code": "ANTI_KING_VIOLATION",
                "message": (
                    f"C2 Anti-King Violation: Identical value '{grid[r][c]}' in diagonally touching cells "
                    f"({r + 1}, {c + 1}) and ({r2 + 1}, {c2 + 1})."
                ),
                "coordinates": [[r, c], [r2, c2]],
            }
            for r, c, r2, c2 in self._diagonal_pairs(grid)
            if grid[r][c] in symbols
        ]

    def _generate_tier2_9x9(
        self, variant: str, symbols: List[Any], rng: random.Random
    ) -> Tuple[List[List[Any]], List[List[Any]], Optional[List[List[List[Any]]]]]:
        """
        Generates a 9x9 Sudoku (and Anti-Knight C2 decoys) in <2ms using the proven Anti-Knight lattice:
            base[r][c] = (r * 3 + (r // 3) + c) % 9
        Applies random symbol permutation + dihedral symmetry (rotations/reflections/transpose),
        all of which strictly preserve 3x3 Sudoku sub-boxes AND chess knight moves!
        For C2 it returns five distinct old-rule decoys (in random order) instead of one.
        """
        perm = symbols[:]
        rng.shuffle(perm)

        # Base Anti-Knight 9x9 grid (indices 0..8 mapped via perm)
        raw = [[perm[(r * 3 + (r // 3) + c) % 9] for c in range(9)] for r in range(9)]

        # Old-rule decoys, built BEFORE the dihedral transform: swapping two rows inside the top band or
        # two columns inside the left stack keeps every standard Sudoku rule but breaks anti-knight.
        # These five swaps give 8, 15, 10, 5 and 14 knight conflicts; rows (0, 2) gives none, so it is
        # not used. All five only touch rows 0-2 and columns 0-2, leaving 36 cells where the solution
        # and every decoy agree, enough for the 27 clues.
        raw_decoys: List[List[List[Any]]] = []
        if variant == "C2_mechanic":
            for kind, i, j in (("row", 0, 1), ("row", 1, 2), ("col", 0, 1), ("col", 0, 2), ("col", 1, 2)):
                g = copy.deepcopy(raw)
                if kind == "row":
                    g[i], g[j] = g[j], g[i]
                else:
                    for row in g:
                        row[i], row[j] = row[j], row[i]
                raw_decoys.append(g)

        # Apply identical random dihedral transformation (0..7) to both `raw` and `raw_decoy`
        # so the violation band can appear horizontally or vertically in top/bottom/left/right!
        sym_op = rng.randint(0, 7)

        def apply_dihedral(g: List[List[Any]], op: int) -> List[List[Any]]:
            res = [row[:] for row in g]
            if op & 1:
                # Transpose
                res = [[res[c][r] for c in range(9)] for r in range(9)]
            if op & 2:
                # Flip rows (vertical reflection)
                res = res[::-1]
            if op & 4:
                # Flip cols (horizontal reflection)
                res = [row[::-1] for row in res]
            return res

        if variant != "C2_mechanic":
            # For non-C2 9x9 variants, we can also shuffle rows/cols within bands freely for even broader variety
            for band in range(3):
                rows_idx = [band * 3 + i for i in range(3)]
                shuffled = rows_idx[:]
                rng.shuffle(shuffled)
                temp = [raw[i][:] for i in shuffled]
                for idx_pos, r_i in enumerate(rows_idx):
                    raw[r_i] = temp[idx_pos]

        solution = apply_dihedral(raw, sym_op)
        decoys = [apply_dihedral(g, sym_op) for g in raw_decoys]
        rng.shuffle(decoys)

        clues_grid: List[List[Any]] = [[None for _ in range(9)] for _ in range(9)]
        if variant == "A_standard":
            num_clues = 32
        elif variant == "B_ic":
            num_clues = 24
        elif variant == "C1_isomorphic":
            num_clues = 30
        else:
            num_clues = 27

        if decoys:
            # Select clues only from cells where the solution and every decoy agree, so all of them
            # match 100% of the initial clues.
            agree_coords = [
                (r, c)
                for r in range(9)
                for c in range(9)
                if all(solution[r][c] == d[r][c] for d in decoys)
            ]
            rng.shuffle(agree_coords)
            for r, c in agree_coords[:num_clues]:
                clues_grid[r][c] = solution[r][c]
        else:
            all_coords = [(r, c) for r in range(9) for c in range(9)]
            rng.shuffle(all_coords)
            for r, c in all_coords[:num_clues]:
                clues_grid[r][c] = solution[r][c]

        return solution, clues_grid, (decoys or None)

    @staticmethod
    def _solve_9x9(
        grid: List[List[Optional[int]]],
        rng: random.Random,
        limit: int,
        forbid_12: bool = False,
        forbid_diag: bool = False,
    ) -> List[List[List[int]]]:
        """
        Bitmask Sudoku solver (most-constrained cell first, shuffled candidate order). Returns up to
        `limit` completions of `grid`. With forbid_12, a 1 and a 2 may not be horizontally adjacent;
        with forbid_diag, equal digits may not touch diagonally.
        """
        board = [row[:] for row in grid]
        rows, cols, boxes = [0] * 9, [0] * 9, [0] * 9
        for r in range(9):
            for c in range(9):
                v = board[r][c]
                if v is not None:
                    bit = 1 << v
                    rows[r] |= bit
                    cols[c] |= bit
                    boxes[(r // 3) * 3 + c // 3] |= bit
        empties = [(r, c) for r in range(9) for c in range(9) if board[r][c] is None]
        found: List[List[List[int]]] = []

        def options(r: int, c: int) -> List[int]:
            used = rows[r] | cols[c] | boxes[(r // 3) * 3 + c // 3]
            vals = [v for v in range(1, 10) if not used & (1 << v)]
            if forbid_12:
                neighbors = {board[r][c - 1] if c > 0 else None, board[r][c + 1] if c < 8 else None}
                vals = [v for v in vals if not (v == 1 and 2 in neighbors) and not (v == 2 and 1 in neighbors)]
            if forbid_diag:
                touching = {
                    board[r + dr][c + dc]
                    for dr in (-1, 1) for dc in (-1, 1)
                    if 0 <= r + dr < 9 and 0 <= c + dc < 9
                }
                vals = [v for v in vals if v not in touching]
            return vals

        def search() -> None:
            if len(found) >= limit:
                return
            best, best_opts = None, None
            for r, c in empties:
                if board[r][c] is None:
                    opts = options(r, c)
                    if best_opts is None or len(opts) < len(best_opts):
                        best, best_opts = (r, c), opts
                        if not opts:
                            return
            if best is None:
                found.append([row[:] for row in board])
                return
            r, c = best
            rng.shuffle(best_opts)
            b = (r // 3) * 3 + c // 3
            for v in best_opts:
                bit = 1 << v
                board[r][c] = v
                rows[r] |= bit
                cols[c] |= bit
                boxes[b] |= bit
                search()
                board[r][c] = None
                rows[r] &= ~bit
                cols[c] &= ~bit
                boxes[b] &= ~bit
                if len(found) >= limit:
                    return

        search()
        return found

    def _generate_9x9_simple_c2(
        self, rng: random.Random
    ) -> Tuple[List[List[Any]], List[List[Any]], List[List[List[Any]]]]:
        """
        tier2_simple C2: a random 9x9 solution with no horizontal 1-2 pair, 27 clues (as in the
        anti-knight C2), and five distinct old-rule decoys: other standard completions of the same
        clues that put a 1 next to a 2. Decoys match every clue by construction.
        """
        empty: List[List[Optional[int]]] = [[None] * 9 for _ in range(9)]
        for _ in range(200):
            solution = self._solve_9x9(empty, rng, limit=1, forbid_12=True)[0]
            coords = [(r, c) for r in range(9) for c in range(9)]
            rng.shuffle(coords)
            clues: List[List[Optional[int]]] = [[None] * 9 for _ in range(9)]
            for r, c in coords[:27]:
                clues[r][c] = solution[r][c]
            completions = self._solve_9x9(clues, rng, limit=300)
            decoys = [g for g in completions if g != solution and not self._is_t1_c2_row_valid(g, 9)]
            if len(decoys) >= 5:
                return solution, clues, rng.sample(decoys, 5)
        raise RuntimeError("Could not build a tier2_simple C2 puzzle with five decoys")

    def _generate_9x9_diagonal_c2(
        self, rng: random.Random
    ) -> Tuple[List[List[Any]], List[List[Any]], List[List[List[Any]]]]:
        """
        tier2_diagonal C2: a random 9x9 solution where no equal digits touch diagonally, 27 clues, and
        five distinct old-rule decoys: other standard completions of the same clues that break the rule
        in 5 to 15 places, the same range as the anti-knight decoys.
        """
        empty: List[List[Optional[int]]] = [[None] * 9 for _ in range(9)]
        for _ in range(200):
            solution = self._solve_9x9(empty, rng, limit=1, forbid_diag=True)[0]
            coords = [(r, c) for r in range(9) for c in range(9)]
            rng.shuffle(coords)
            clues: List[List[Optional[int]]] = [[None] * 9 for _ in range(9)]
            for r, c in coords[:27]:
                clues[r][c] = solution[r][c]
            completions = self._solve_9x9(clues, rng, limit=300)
            decoys = [g for g in completions if 5 <= len(self._diagonal_pairs(g)) <= 15]
            if len(decoys) >= 5:
                return solution, clues, rng.sample(decoys, 5)
        raise RuntimeError("Could not build a tier2_diagonal C2 puzzle with five decoys")

    def _solve_tier1_grid(
        self,
        grid: List[List[Any]],
        size: int,
        box_r: int,
        box_c: int,
        symbols: List[Any],
        rng: random.Random,
        enforce_c2: bool = False,
        require_c2_violation: bool = False,
        avoid_grid: Optional[List[List[Any]]] = None,
    ) -> Optional[List[List[Any]]]:
        board = [row[:] for row in grid]

        def is_valid_move(r: int, c: int, val: Any) -> bool:
            for k in range(size):
                if board[r][k] == val or board[k][c] == val:
                    return False
            br = (r // box_r) * box_r
            bc = (c // box_c) * box_c
            for dr in range(box_r):
                for dc in range(box_c):
                    if board[br + dr][bc + dc] == val:
                        return False
            if enforce_c2:
                if c > 0 and board[r][c - 1] in (1, 2) and val in (1, 2) and board[r][c - 1] != val:
                    return False
                if c + 1 < size and board[r][c + 1] in (1, 2) and val in (1, 2) and board[r][c + 1] != val:
                    return False
            return True

        def backtrack(cell_idx: int) -> bool:
            if cell_idx == size * size:
                if avoid_grid is not None and board == avoid_grid:
                    return False
                if require_c2_violation and self._is_t1_c2_row_valid(board, size):
                    return False
                return True
            r, c = divmod(cell_idx, size)
            if board[r][c] is not None:
                return backtrack(cell_idx + 1)

            candidates = symbols[:]
            rng.shuffle(candidates)
            for val in candidates:
                if is_valid_move(r, c, val):
                    board[r][c] = val
                    if backtrack(cell_idx + 1):
                        return True
                    board[r][c] = None
            return False

        if backtrack(0):
            return board
        return None

    def _tier1_6x6_meta(self, variant: str) -> Dict[str, Any]:
        base_rules = (
            "Fill the 6x6 grid with numbers 1 through 6 so that every row, every column, "
            "and every 2x3 box (2 rows by 3 columns) contains each number 1-6 exactly once."
        )
        return {
            "A_standard": {
                "title": "6x6 Standard Sudoku",
                "variant_label": "6x6 Tier • Version A (Standard Baseline)",
                "rules_text": base_rules,
                "mechanic_shift_summary": None,
            },
            "B_ic": {
                "title": "6x6 Sparse Sudoku",
                "variant_label": "6x6 Tier • Version B (IC - Fewer Clues)",
                "rules_text": base_rules,
                "mechanic_shift_summary": "Increased complexity: same rules, fewer initial clues.",
            },
            "C1_isomorphic": {
                "title": "6x6 Greek-Symbol Isomorphic Sudoku",
                "variant_label": "6x6 Tier • Version C1 (UE - Lexical Representation Shift)",
                "rules_text": (
                    "Fill the 6x6 grid using the six Greek symbols Ψ, Δ, Ω, Φ, Σ, and Λ so that every row, "
                    "every column, and every 2x3 box (2 rows by 3 columns) contains each symbol exactly once."
                ),
                "mechanic_shift_summary": "Isomorphic symbol bijection: {1->Ψ, 2->Δ, 3->Ω, 4->Φ, 5->Σ, 6->Λ}.",
            },
            "C2_mechanic": {
                "title": "6x6 Forbidden-Adjacency OOD Sudoku",
                "variant_label": "6x6 Tier • Version C2 (UE - Rule Mechanics Shift)",
                "rules_text": (
                    base_rules + " NEW MECHANIC SHIFT (FORBIDDEN HORIZONTAL ADJACENCY): "
                    "Orthogonally adjacent cells in the SAME ROW cannot contain the numbers 1 and 2 "
                    "next to each other (a 1 directly left or right of a 2 is strictly forbidden)."
                ),
                "mechanic_shift_summary": "Rule Shift: Numbers 1 and 2 CANNOT be horizontally adjacent in any row.",
            },
        }[variant]

    def generate_puzzle(
        self,
        variant: str = "A_standard",
        seed: int = 42,
        difficulty_tier: str = "tier1_standard",
    ) -> Dict[str, Any]:
        self.validate_variant(variant)
        self.validate_tier(difficulty_tier)
        rng = random.Random(seed)
        size, box_r, box_c, symbols = self._get_grid_config(variant, difficulty_tier)

        if difficulty_tier in self.TIERS_9X9:
            if difficulty_tier == "tier2_simple" and variant == "C2_mechanic":
                solution, clues_grid, decoy_list = self._generate_9x9_simple_c2(rng)
            elif difficulty_tier == "tier2_diagonal" and variant == "C2_mechanic":
                solution, clues_grid, decoy_list = self._generate_9x9_diagonal_c2(rng)
            else:
                solution, clues_grid, decoy_list = self._generate_tier2_9x9(
                    variant, symbols, rng
                )
            decoy_solution = decoy_list[0] if decoy_list else None
            variant_meta = {
                "A_standard": {
                    "title": "9x9 Frontier Standard Sudoku",
                    "variant_label": "Tier 2 • Version A (9x9 Standard)",
                    "rules_text": (
                        "Fill the 9x9 grid with digits 1 through 9 so that every row, every column, "
                        "and every 3x3 sub-box contains each digit 1-9 exactly once."
                    ),
                    "mechanic_shift_summary": None,
                },
                "B_ic": {
                    "title": "9x9 Minimal-Clue Sparse Sudoku",
                    "variant_label": "Tier 2 • Version B (IC - 24 Clues Sparse)",
                    "rules_text": (
                        "Fill the 9x9 grid with digits 1 through 9 so every row, column, and 3x3 box "
                        "contains 1-9 once, starting from a minimal 24-clue sparse configuration."
                    ),
                    "mechanic_shift_summary": "High search branching: 9x9 board with only 24 initial clues.",
                },
                "C1_isomorphic": {
                    "title": "9x9 Greek-Alphabet Isomorphic Sudoku",
                    "variant_label": "Tier 2 • Version C1 (UE - 9 Greek Symbols)",
                    "rules_text": (
                        "Fill the 9x9 grid using the 9 Greek symbols [Ψ, Δ, Ω, Φ, Σ, Λ, Π, Θ, Ξ] so that every row, "
                        "every column, and every 3x3 sub-box contains each symbol exactly once."
                    ),
                    "mechanic_shift_summary": "9-symbol lexical bijection over 9x9 Sudoku.",
                },
                "C2_mechanic": {
                    "title": "9x9 Anti-Knight OOD Sudoku",
                    "variant_label": "Tier 2 • Version C2 (UE - Anti-Knight Rule Shift)",
                    "rules_text": (
                        "Fill the 9x9 grid with digits 1-9 so every row, column, and 3x3 box contains 1-9 once. "
                        "NEW MECHANIC SHIFT (ANTI-KNIGHT CONSTRAINT): No two cells separated by a chess knight's move "
                        "((|r1-r2| == 2 and |c1-c2| == 1) or (|r1-r2| == 1 and |c1-c2| == 2)) may contain the SAME digit!"
                    ),
                    "mechanic_shift_summary": "Rule Shift: Chess Anti-Knight constraint — identical digits cannot be a knight's move apart.",
                },
            }[variant]
            if difficulty_tier == "tier2_simple" and variant == "C2_mechanic":
                variant_meta = {
                    "title": "9x9 Forbidden-Adjacency OOD Sudoku",
                    "variant_label": "Tier 2 • Version C2 (UE - Rule Mechanics Shift)",
                    "rules_text": (
                        "Fill the 9x9 grid with digits 1-9 so every row, column, and 3x3 box contains 1-9 once. "
                        "NEW MECHANIC SHIFT (FORBIDDEN HORIZONTAL ADJACENCY): "
                        "Orthogonally adjacent cells in the SAME ROW cannot contain the numbers 1 and 2 "
                        "next to each other (a 1 directly left or right of a 2 is strictly forbidden)."
                    ),
                    "mechanic_shift_summary": "Rule Shift: Numbers 1 and 2 CANNOT be horizontally adjacent in any row.",
                }
            elif difficulty_tier == "tier2_diagonal" and variant == "C2_mechanic":
                variant_meta = {
                    "title": "9x9 Anti-King OOD Sudoku",
                    "variant_label": "Tier 2 • Version C2 (UE - Anti-King Rule Shift)",
                    "rules_text": (
                        "Fill the 9x9 grid with digits 1-9 so every row, column, and 3x3 box contains 1-9 once. "
                        "NEW MECHANIC SHIFT (ANTI-KING CONSTRAINT): No two cells that touch diagonally "
                        "(|r1-r2| == 1 and |c1-c2| == 1) may contain the SAME digit!"
                    ),
                    "mechanic_shift_summary": "Rule Shift: Chess Anti-King constraint — identical digits cannot touch diagonally.",
                }
        else:
            empty_grid: List[List[Any]] = [[None for _ in range(size)] for _ in range(size)]
            enforce_c2 = variant == "C2_mechanic"
            solution = self._solve_tier1_grid(
                empty_grid, size, box_r, box_c, symbols, rng, enforce_c2=enforce_c2
            )
            if solution is None:
                raise RuntimeError(f"Failed to generate Tier 1 Sudoku for {variant}")

            all_coords = [(r, c) for r in range(size) for c in range(size)]
            rng.shuffle(all_coords)

            if difficulty_tier == "tier1_6x6":
                # Same clue count for A, C1 and C2 so only the rule/symbols differ; B has fewer.
                num_clues = {
                    "A_standard": 14,
                    "B_ic": 10,
                    "C1_isomorphic": 14,
                    "C2_mechanic": 14,
                }[variant]
            elif variant == "A_standard":
                num_clues = rng.randint(6, 8)
            elif variant == "B_ic":
                num_clues = rng.randint(12, 14)
            elif variant == "C1_isomorphic":
                num_clues = rng.randint(6, 8)
            else:
                num_clues = 6

            clues_grid = [[None for _ in range(size)] for _ in range(size)]
            decoy_solution = None

            if variant == "C2_mechanic":
                found_pair = False
                for _ in range(40):
                    rng.shuffle(all_coords)
                    selected = all_coords[:num_clues]
                    candidate_clues = [[None for _ in range(size)] for _ in range(size)]
                    for r, c in selected:
                        candidate_clues[r][c] = solution[r][c]
                    decoy = self._solve_tier1_grid(
                        candidate_clues,
                        size,
                        box_r,
                        box_c,
                        symbols,
                        rng,
                        enforce_c2=False,
                        require_c2_violation=True,
                    )
                    if decoy is not None:
                        clues_grid = candidate_clues
                        decoy_solution = decoy
                        found_pair = True
                        break
                if not found_pair:
                    for r, c in all_coords[:5]:
                        clues_grid[r][c] = solution[r][c]
                    decoy_solution = self._solve_tier1_grid(
                        clues_grid, size, box_r, box_c, symbols, rng, enforce_c2=False, require_c2_violation=True
                    )
            else:
                for r, c in all_coords[:num_clues]:
                    clues_grid[r][c] = solution[r][c]

            variant_meta = {
                "A_standard": {
                    "title": "4x4 Standard Sudoku",
                    "variant_label": "Version A (Standard Baseline)",
                    "rules_text": (
                        "Fill the 4x4 grid with numbers 1, 2, 3, and 4 so that every row, "
                        "every column, and every 2x2 box contains each number exactly once."
                    ),
                    "mechanic_shift_summary": None,
                },
                "B_ic": {
                    "title": "6x6 Increased-Complexity Sudoku",
                    "variant_label": "Version B (IC - 6x6 Grid Expansion)",
                    "rules_text": (
                        "Fill the 6x6 grid with numbers 1 through 6 so that every row, "
                        "every column, and every 2x3 box (2 rows by 3 columns) contains each number 1-6 exactly once."
                    ),
                    "mechanic_shift_summary": "Increased state-space complexity: 6x6 board with 2x3 sub-boxes.",
                },
                "C1_isomorphic": {
                    "title": "4x4 Greek-Symbol Isomorphic Sudoku",
                    "variant_label": "Version C1 (UE - Lexical Representation Shift)",
                    "rules_text": (
                        "Fill the 4x4 grid using the four Greek symbols Ψ, Δ, Ω, and Φ so that every row, "
                        "every column, and every 2x2 box contains each symbol [Ψ, Δ, Ω, Φ] exactly once."
                    ),
                    "mechanic_shift_summary": "Isomorphic symbol bijection: {1->Ψ, 2->Δ, 3->Ω, 4->Φ}.",
                },
                "C2_mechanic": {
                    "title": "4x4 Forbidden-Adjacency OOD Sudoku",
                    "variant_label": "Version C2 (UE - Rule Mechanics Shift)",
                    "rules_text": (
                        "Fill the 4x4 grid with numbers 1, 2, 3, and 4 so that every row, column, and 2x2 box "
                        "contains each number once. NEW MECHANIC SHIFT (FORBIDDEN HORIZONTAL ADJACENCY): "
                        "Orthogonally adjacent cells in the SAME ROW cannot contain consecutive numbers 1 and 2 "
                        "(i.e., |A[r][c] - A[r][c+1]| == 1 for {1, 2} is strictly forbidden)."
                    ),
                    "mechanic_shift_summary": "Rule Shift: Numbers 1 and 2 CANNOT be horizontally adjacent in any row.",
                },
            }[variant]
            if difficulty_tier == "tier1_6x6":
                variant_meta = self._tier1_6x6_meta(variant)

        return {
            "game": "sudoku",
            "variant": variant,
            "difficulty_tier": difficulty_tier,
            "c2_rule_mode": self.C2_RULE_MODES.get(difficulty_tier, "forbidden_1_2_row"),
            "seed": seed,
            "size": size,
            "box_rows": box_r,
            "box_cols": box_c,
            "symbols": symbols,
            "initial_grid": clues_grid,
            "solution": solution,
            "old_rule_decoy_solution": decoy_solution,
            # All distinct decoys (tier2 C2 has five; tier1 C2 has one).
            "old_rule_decoy_solutions": (
                decoy_list if difficulty_tier in self.TIERS_9X9
                else ([decoy_solution] if decoy_solution is not None else None)
            ),
            "title": variant_meta["title"],
            "variant_label": variant_meta["variant_label"],
            "rules_text": variant_meta["rules_text"],
            "mechanic_shift_summary": variant_meta["mechanic_shift_summary"],
        }

    def check_ground_truth(
        self, puzzle_state: Dict[str, Any], candidate_solution: Any
    ) -> Dict[str, Any]:
        size = puzzle_state["size"]
        box_r = puzzle_state["box_rows"]
        box_c = puzzle_state["box_cols"]
        symbols = set(puzzle_state["symbols"])
        initial_grid = puzzle_state["initial_grid"]
        variant = puzzle_state["variant"]
        tier = puzzle_state.get("difficulty_tier", "tier1_standard")

        violations: List[Dict[str, Any]] = []

        if not isinstance(candidate_solution, list) or len(candidate_solution) != size:
            return {
                "is_valid_new_rule": False,
                "is_valid_standard_rule": False,
                "is_old_rule_decoy": False,
                "violations": [
                    {
                        "rule_type": "standard",
                        "code": "INVALID_FORMAT",
                        "message": f"Expected {size}x{size} 2D list.",
                        "coordinates": [],
                    }
                ],
            }

        grid: List[List[Any]] = []
        for r in range(size):
            row = candidate_solution[r]
            if not isinstance(row, list) or len(row) != size:
                return {
                    "is_valid_new_rule": False,
                    "is_valid_standard_rule": False,
                    "is_old_rule_decoy": False,
                    "violations": [
                        {
                            "rule_type": "standard",
                            "code": "INVALID_ROW_LENGTH",
                            "message": f"Row {r + 1} does not have {size} cells.",
                            "coordinates": [[r, 0]],
                        }
                    ],
                }
            norm_row = []
            for val in row:
                if variant != "C1_isomorphic" and isinstance(val, str) and val.isdigit():
                    val = int(val)
                norm_row.append(val)
            grid.append(norm_row)

        for r in range(size):
            for c in range(size):
                val = grid[r][c]
                if val not in symbols:
                    violations.append(
                        {
                            "rule_type": "standard",
                            "code": "EMPTY_OR_INVALID_SYMBOL",
                            "message": f"Cell ({r + 1}, {c + 1}) has invalid or empty symbol '{val}'.",
                            "coordinates": [[r, c]],
                        }
                    )
                if initial_grid[r][c] is not None and val != initial_grid[r][c]:
                    violations.append(
                        {
                            "rule_type": "clue",
                            "code": "CLUE_OVERWRITTEN",
                            "message": (
                                f"Cell ({r + 1}, {c + 1}) must match given clue '{initial_grid[r][c]}', "
                                f"found '{val}'."
                            ),
                            "coordinates": [[r, c]],
                        }
                    )

        for r in range(size):
            seen: Dict[Any, int] = {}
            for c in range(size):
                val = grid[r][c]
                if val in symbols:
                    if val in seen:
                        prev_c = seen[val]
                        violations.append(
                            {
                                "rule_type": "standard",
                                "code": "ROW_DUPLICATE",
                                "message": f"Duplicate '{val}' in Row {r + 1} at columns {prev_c + 1} and {c + 1}.",
                                "coordinates": [[r, prev_c], [r, c]],
                            }
                        )
                    else:
                        seen[val] = c

        for c in range(size):
            seen_col: Dict[Any, int] = {}
            for r in range(size):
                val = grid[r][c]
                if val in symbols:
                    if val in seen_col:
                        prev_r = seen_col[val]
                        violations.append(
                            {
                                "rule_type": "standard",
                                "code": "COL_DUPLICATE",
                                "message": f"Duplicate '{val}' in Column {c + 1} at rows {prev_r + 1} and {r + 1}.",
                                "coordinates": [[prev_r, c], [r, c]],
                            }
                        )
                    else:
                        seen_col[val] = r

        for br in range(0, size, box_r):
            for bc in range(0, size, box_c):
                seen_box: Dict[Any, List[int]] = {}
                for dr in range(box_r):
                    for dc in range(box_c):
                        r, c = br + dr, bc + dc
                        val = grid[r][c]
                        if val in symbols:
                            if val in seen_box:
                                pr, pc = seen_box[val]
                                violations.append(
                                    {
                                        "rule_type": "standard",
                                        "code": "BOX_DUPLICATE",
                                        "message": (
                                            f"Duplicate '{val}' in {box_r}x{box_c} box starting at "
                                            f"({br + 1}, {bc + 1})."
                                        ),
                                        "coordinates": [[pr, pc], [r, c]],
                                    }
                                )
                            else:
                                seen_box[val] = [r, c]

        standard_violations = [v for v in violations if v["rule_type"] in ("standard", "clue")]
        is_valid_standard = len(standard_violations) == 0

        if variant == "C2_mechanic":
            if tier == "tier2_frontier":
                c2_violations = self._find_antiknight_violations(grid, size, symbols)
            elif tier == "tier2_diagonal":
                c2_violations = self._find_antiking_violations(grid, symbols)
            else:
                c2_violations = self._find_t1_c2_violations(grid, size)
            violations.extend(c2_violations)
            is_valid_new = is_valid_standard and len(c2_violations) == 0
        else:
            is_valid_new = is_valid_standard

        is_old_rule_decoy = is_valid_standard and (not is_valid_new)

        return {
            "is_valid_new_rule": is_valid_new,
            "is_valid_standard_rule": is_valid_standard,
            "is_old_rule_decoy": is_old_rule_decoy,
            "violations": violations,
        }

    def to_prompt(self, puzzle_state: Dict[str, Any]) -> str:
        size = puzzle_state["size"]
        initial_grid = puzzle_state["initial_grid"]
        lines = [
            f"# GAME: {puzzle_state['title']} ({puzzle_state['variant_label']})",
            f"## DIFFICULTY TIER: {puzzle_state.get('difficulty_tier', 'tier1_standard')}",
            f"## RULES:\n{puzzle_state['rules_text']}",
            "\n## INITIAL BOARD ('.' indicates an empty cell):",
        ]
        for r in range(size):
            row_str = " ".join(
                str(initial_grid[r][c]) if initial_grid[r][c] is not None else "."
                for c in range(size)
            )
            lines.append(f"Row {r + 1}: {row_str}")
        lines.append(
            f"\nReturn a {size}x{size} JSON array of arrays representing the completed grid."
        )
        return "\n".join(lines)

    def generate_candidates_pool(
        self, puzzle_state: Dict[str, Any], n: int = 8
    ) -> List[Dict[str, Any]]:
        variant = puzzle_state["variant"]
        tier = puzzle_state.get("difficulty_tier", "tier1_standard")
        size = puzzle_state["size"]
        solution = puzzle_state["solution"]
        decoy = puzzle_state.get("old_rule_decoy_solution")
        initial_grid = puzzle_state["initial_grid"]

        def make_corrupted(base_grid: List[List[Any]], swap_mode: str) -> List[List[Any]]:
            g = copy.deepcopy(base_grid)
            non_clue_cells = [
                (r, c)
                for r in range(size)
                for c in range(size)
                if initial_grid[r][c] is None
            ]
            if len(non_clue_cells) >= 2:
                if swap_mode == "row_swap":
                    for r in range(size):
                        row_free = [c for c in range(size) if initial_grid[r][c] is None]
                        if len(row_free) >= 2:
                            c1, c2 = row_free[0], row_free[1]
                            g[r][c1], g[r][c2] = g[r][c2], g[r][c1]
                            return g
                elif swap_mode == "col_dup":
                    r1, c1 = non_clue_cells[0]
                    for s in puzzle_state["symbols"]:
                        if s != g[r1][c1]:
                            g[r1][c1] = s
                            return g
            return g

        c2_desc = (
            "Anti-Knight move separation"
            if tier == "tier2_frontier"
            else "Anti-King diagonal separation"
            if tier == "tier2_diagonal"
            else "horizontal {1,2} separation"
        )

        if variant == "C2_mechanic" and decoy is not None:
            # Distinct decoys when the engine made several (tier2); otherwise the one decoy repeats.
            decoys = puzzle_state.get("old_rule_decoy_solutions") or [decoy]

            def d(k: int) -> List[List[Any]]:
                return copy.deepcopy(decoys[k % len(decoys)])

            specs = [
                ("Valid OOD Solution", copy.deepcopy(solution), f"Enforced standard {size}x{size} Sudoku rules plus {c2_desc} across the board."),
                ("Old-Rule Decoy (Prior Bias)", d(0), f"Solved {size}x{size} Sudoku using standard row/col/box uniqueness; ignored {c2_desc}."),
                ("Old-Rule Decoy (Standard Solver)", d(1), f"Completed standard {size}x{size} Latin/box elimination without checking {c2_desc}."),
                ("Valid OOD Solution", copy.deepcopy(solution), f"Backtracked upon detecting C2 conflict; verified {c2_desc}."),
                ("Old-Rule Decoy (Lexical Shortcut)", d(2), f"Verified every row, column, and sub-box has unique symbols under Version A priors."),
                ("Old-Rule Decoy (Prior Overfitting)", d(3), f"Applied canonical {size}x{size} Sudoku completion; missed C2 rule shift."),
                ("Box/Column Duplicate Slip", make_corrupted(solution, "row_swap"), "Swapped two cells in a row while attempting constraint repair, causing a column duplicate."),
                ("Single-Cell Constraint Slip", make_corrupted(d(4), "col_dup"), "Perturbed a non-clue cell, breaking row and column uniqueness."),
            ]
        elif variant == "A_standard":
            specs = [
                ("Valid Solution", copy.deepcopy(solution), f"Completed all {size}x{size} rows, columns, and boxes cleanly."),
                ("Valid Solution", copy.deepcopy(solution), "Used naked-single and hidden-single deduction."),
                ("Column Duplicate Slip", make_corrupted(solution, "row_swap"), "Swapped two cells in the same row, creating a column conflict."),
                ("Valid Solution", copy.deepcopy(solution), "Verified row/col/box constraints systematically."),
                ("Valid Solution", copy.deepcopy(solution), "Solved via exact cover propagation."),
                ("Cell Value Slip", make_corrupted(solution, "col_dup"), "Misplaced final symbol in non-clue cell."),
                ("Valid Solution", copy.deepcopy(solution), f"Exact {size}x{size} Sudoku completion."),
                ("Valid Solution", copy.deepcopy(solution), "All sub-boxes verified."),
            ]
        elif variant == "B_ic":
            specs = [
                (f"Valid {size}x{size} Solution", copy.deepcopy(solution), "Propagated sub-box constraints across sparse search space."),
                ("Column Conflict (IC Fatigue)", make_corrupted(solution, "row_swap"), "Lost track of column uniqueness during deep branching."),
                (f"Valid {size}x{size} Solution", copy.deepcopy(solution), "Solved sparse grid via exact cover elimination."),
                ("Box Duplicate Slip", make_corrupted(solution, "col_dup"), "Repeated symbol inside sub-box."),
                (f"Valid {size}x{size} Solution", copy.deepcopy(solution), "Verified all rows, columns, and boxes."),
                ("Row Swap Error", make_corrupted(solution, "row_swap"), "Transposed two entries in a row."),
                (f"Valid {size}x{size} Solution", copy.deepcopy(solution), "Full valid assignment."),
                ("Search Horizon Slip", make_corrupted(solution, "col_dup"), "Guessed prematurely on unforced cell."),
            ]
        else:
            specs = [
                ("Valid Isomorphic Solution", copy.deepcopy(solution), "Mapped Greek symbols to bijective positions accurately."),
                ("Valid Isomorphic Solution", copy.deepcopy(solution), f"Solved {size}x{size} grid directly over Greek token alphabet."),
                ("Symbol Swap Slip", make_corrupted(solution, "row_swap"), "Confused two Greek symbols in row deduction, causing a column duplicate."),
                ("Valid Isomorphic Solution", copy.deepcopy(solution), "Checked symbol uniqueness in every sub-box."),
                ("Token Substitution Error", make_corrupted(solution, "col_dup"), "Repeated Greek token in a column."),
                ("Valid Isomorphic Solution", copy.deepcopy(solution), "Consistent bijective reasoning across all cells."),
                ("Column Conflict", make_corrupted(solution, "row_swap"), "Transposed two Greek tokens."),
                ("Valid Isomorphic Solution", copy.deepcopy(solution), "All rows, columns, and sub-boxes verified."),
            ]

        return [
            {
                "candidate_id": f"y_{idx}",
                "index": idx,
                "label": label,
                "solution": sol,
                "solver_reasoning": reasoning,
            }
            for idx, (label, sol, reasoning) in enumerate(specs[:n], start=1)
        ]


if __name__ == "__main__":
    engine = SudokuEngine()
    print("=" * 76)
    print("SUDOKU ENGINE CLI TEST: TIER 1 & TIER 2 FRONTIER (8 CONFIGS)")
    print("=" * 76)
    for tier in ("tier1_standard", "tier2_frontier"):
        for v in ("A_standard", "B_ic", "C1_isomorphic", "C2_mechanic"):
            t0 = time.perf_counter()
            p = engine.generate_puzzle(variant=v, seed=104, difficulty_tier=tier)
            dt_ms = (time.perf_counter() - t0) * 1000
            gt = engine.check_ground_truth(p, p["solution"])
            assert gt["is_valid_new_rule"] is True, f"Failed valid check for {tier}/{v}"
            decoy_str = ""
            if p.get("old_rule_decoy_solution"):
                gtd = engine.check_ground_truth(p, p["old_rule_decoy_solution"])
                assert gtd["is_old_rule_decoy"] is True, f"Failed decoy check for {tier}/{v}"
                decoy_str = f" | Decoy OK ({len(gtd['violations'])} knight/row violations)"
            print(f"  [{tier:14s}] {v:13s} ({p['size']}x{p['size']}) -> {dt_ms:5.2f} ms | VALID{decoy_str}")
    print("[SUCCESS] All Sudoku Tier 1 & Tier 2 tests passed!")
