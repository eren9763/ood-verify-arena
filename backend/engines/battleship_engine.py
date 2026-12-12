import copy
import random
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

if __name__ == "__main__" and __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engines.base_engine import BaseEngine


class BattleshipEngine(BaseEngine):
    """
    Standalone Solitaire Battleship Engine supporting 2 Difficulty Tiers x 4 Variants:
      - tier1_standard:
          * Grid: 6x6, Fleet: [3, 2, 2, 1, 1, 1] (10 segments)
          * C2_mechanic: Planar Diagonal Contact & Relay + Every Row >= 1
      - tier2_frontier (Frontier Hard):
          * Grid: 8x8, Fleet: [4, 3, 2, 2, 1, 1, 1] (14 segments)
          * C2_mechanic (wrap-around sea): Row 8 neighbours Row 1 and Column 8 neighbours Column 1.
            Ships still may not touch, not even diagonally, and this also holds across the wrapped
            edges. Old-rule decoys are other boards with the same counts that are valid on a flat
            grid but have a contact across the wrapped edge.
    """

    TIER_SPECS = {
        "tier1_standard": {"size": 6, "fleet": [3, 2, 2, 1, 1, 1]},
        "tier2_frontier": {"size": 8, "fleet": [4, 3, 2, 2, 1, 1, 1]},
    }

    def _get_spec(self, difficulty_tier: str) -> Tuple[int, List[int]]:
        spec = self.TIER_SPECS.get(difficulty_tier, self.TIER_SPECS["tier1_standard"])
        return spec["size"], list(spec["fleet"])

    def _extract_planar_ships(
        self, grid: List[List[int]], size: int
    ) -> Tuple[List[List[Tuple[int, int]]], List[Dict[str, Any]]]:
        visited: Set[Tuple[int, int]] = set()
        ships: List[List[Tuple[int, int]]] = []
        shape_violations: List[Dict[str, Any]] = []

        for r in range(size):
            for c in range(size):
                if grid[r][c] == 1 and (r, c) not in visited:
                    comp: List[Tuple[int, int]] = []
                    queue = [(r, c)]
                    visited.add((r, c))
                    while queue:
                        cr, cc = queue.pop(0)
                        comp.append((cr, cc))
                        for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                            nr, nc = cr + dr, cc + dc
                            if 0 <= nr < size and 0 <= nc < size:
                                if grid[nr][nc] == 1 and (nr, nc) not in visited:
                                    visited.add((nr, nc))
                                    queue.append((nr, nc))
                    comp.sort()
                    rows = {pt[0] for pt in comp}
                    cols = {pt[1] for pt in comp}
                    if len(rows) > 1 and len(cols) > 1:
                        shape_violations.append(
                            {
                                "rule_type": "standard",
                                "code": "ORTHOGONAL_SHIP_COLLISION",
                                "message": (
                                    f"Orthogonal collision / bent ship component of size {len(comp)} at "
                                    f"{[(pt[0] + 1, pt[1] + 1) for pt in comp]}: distinct ships cannot touch orthogonally."
                                ),
                                "coordinates": [[pt[0], pt[1]] for pt in comp],
                            }
                        )
                    ships.append(comp)
        return ships, shape_violations

    def _find_toroidal_wrap_orthogonal_collisions(
        self, ships: List[List[Tuple[int, int]]], size: int
    ) -> List[Dict[str, Any]]:
        """
        Detects distinct planar ships touching orthogonally across wrapped torus boundaries:
          - Row 0 and Row (size - 1) at same column c
          - Col 0 and Col (size - 1) at same row r
        """
        cell_to_ship = {pt: idx for idx, comp in enumerate(ships) for pt in comp}
        violations: List[Dict[str, Any]] = []

        for c in range(size):
            s_top = cell_to_ship.get((0, c))
            s_bot = cell_to_ship.get((size - 1, c))
            if s_top is not None and s_bot is not None and s_top != s_bot:
                violations.append(
                    {
                        "rule_type": "new_mechanic",
                        "code": "TOROIDAL_ROW_WRAP_COLLISION",
                        "message": (
                            f"C2 Toroidal Wrap Collision: Ship at (1, {c + 1}) touches ship at "
                            f"({size}, {c + 1}) orthogonally across wrapped top-bottom sea border!"
                        ),
                        "coordinates": [[0, c], [size - 1, c]],
                    }
                )

        for r in range(size):
            s_left = cell_to_ship.get((r, 0))
            s_right = cell_to_ship.get((r, size - 1))
            if s_left is not None and s_right is not None and s_left != s_right:
                violations.append(
                    {
                        "rule_type": "new_mechanic",
                        "code": "TOROIDAL_COL_WRAP_COLLISION",
                        "message": (
                            f"C2 Toroidal Wrap Collision: Ship at ({r + 1}, 1) touches ship at "
                            f"({r + 1}, {size}) orthogonally across wrapped left-right sea border!"
                        ),
                        "coordinates": [[r, 0], [r, size - 1]],
                    }
                )
        return violations

    def _find_diagonal_contacts(
        self,
        ships: List[List[Tuple[int, int]]],
        size: int,
        toroidal: bool = False,
    ) -> List[Tuple[Tuple[int, int], Tuple[int, int]]]:
        cell_to_ship: Dict[Tuple[int, int], int] = {
            pt: idx for idx, comp in enumerate(ships) for pt in comp
        }
        contacts: List[Tuple[Tuple[int, int], Tuple[int, int]]] = []
        seen_pairs: Set[Tuple[Tuple[int, int], Tuple[int, int]]] = set()

        for (r, c), s_idx in cell_to_ship.items():
            for dr, dc in [(-1, -1), (-1, 1), (1, -1), (1, 1)]:
                if toroidal:
                    nr, nc = (r + dr) % size, (c + dc) % size
                else:
                    nr, nc = r + dr, c + dc
                    if not (0 <= nr < size and 0 <= nc < size):
                        continue
                other_idx = cell_to_ship.get((nr, nc))
                if other_idx is not None and other_idx != s_idx:
                    pair = tuple(sorted([(r, c), (nr, nc)]))
                    if pair not in seen_pairs:
                        seen_pairs.add(pair)
                        contacts.append((pair[0], pair[1]))
        return contacts

    def _generate_standard_board(
        self,
        size: int,
        fleet: List[int],
        rng: random.Random,
        require_all_rows_nonempty: bool = False,
        forbid_toroidal_wrap_ortho: bool = False,
        forbid_toroidal_diag: bool = False,
    ) -> List[List[int]]:
        for _ in range(900):
            grid = [[0 for _ in range(size)] for _ in range(size)]
            success = True
            for ship_len in fleet:
                placements: List[List[Tuple[int, int]]] = []
                for horiz in (True, False):
                    max_r = size if horiz else size - ship_len + 1
                    max_c = size - ship_len + 1 if horiz else size
                    for r in range(max_r):
                        for c in range(max_c):
                            cells = [
                                (r, c + k) if horiz else (r + k, c)
                                for k in range(ship_len)
                            ]
                            ok = True
                            for cr, cc in cells:
                                for dr in (-1, 0, 1):
                                    for dc in (-1, 0, 1):
                                        if forbid_toroidal_diag:
                                            nr, nc = (cr + dr) % size, (cc + dc) % size
                                            if grid[nr][nc] == 1:
                                                ok = False
                                                break
                                        else:
                                            nr, nc = cr + dr, cc + dc
                                            if 0 <= nr < size and 0 <= nc < size and grid[nr][nc] == 1:
                                                ok = False
                                                break
                                    if not ok:
                                        break
                                if ok and forbid_toroidal_wrap_ortho:
                                    for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                                        nr, nc = (cr + dr) % size, (cc + dc) % size
                                        if grid[nr][nc] == 1:
                                            ok = False
                                            break
                                if not ok:
                                    break
                            if ok:
                                placements.append(cells)
                if not placements:
                    success = False
                    break
                if require_all_rows_nonempty:
                    empty_row_placements = [
                        p for p in placements if any(sum(grid[pt[0]]) == 0 for pt in p)
                    ]
                    if empty_row_placements:
                        placements = empty_row_placements
                chosen = rng.choice(placements)
                for cr, cc in chosen:
                    grid[cr][cc] = 1
            if success:
                if require_all_rows_nonempty and any(sum(grid[r]) == 0 for r in range(size)):
                    continue
                return grid
        raise RuntimeError(f"Could not place {size}x{size} fleet")

    def _generate_c2_pair(
        self, size: int, fleet: List[int], rng: random.Random, toroidal: bool
    ) -> Tuple[List[List[int]], List[List[int]]]:
        """
        Generates (c2_solution, old_rule_decoy) with IDENTICAL row sums, col sums, and fleet:
          - `old_rule_decoy`: strict planar 8-neighbor isolation (0 diagonal contacts, or toroidal edge collision
            that is invisible on a planar grid -> `is_valid_standard_rule == True`, `is_valid_new_rule == False`!)
          - `c2_solution`: valid orthogonal isolation (including toroidal wrap when toroidal=True),
            every row >= 1, and >= 1 diagonal ship contact!
        """
        for _ in range(900):
            decoy = self._generate_standard_board(
                size=size,
                fleet=fleet,
                rng=rng,
                require_all_rows_nonempty=True,
                forbid_toroidal_wrap_ortho=toroidal,
                forbid_toroidal_diag=False,
            )
            ships, shape_v = self._extract_planar_ships(decoy, size)
            if shape_v:
                continue
            # Ensure decoy actually violates C2 (either missing toroidal diagonal contact or has toroidal wrap collision)
            decoy_wrap_v = (
                self._find_toroidal_wrap_orthogonal_collisions(ships, size) if toroidal else []
            )
            decoy_diag = self._find_diagonal_contacts(ships, size, toroidal=toroidal)
            if toroidal and len(decoy_wrap_v) == 0 and len(decoy_diag) > 0:
                # Decoy accidentally satisfied toroidal C2; skip so decoy is a true Old-Rule Decoy
                continue

            subs = [comp[0] for comp in ships if len(comp) == 1]
            for i in range(len(subs)):
                for j in range(i + 1, len(subs)):
                    r1, c1 = subs[i]
                    r2, c2 = subs[j]
                    if r1 == r2 or c1 == c2:
                        continue
                    if decoy[r1][c2] == 1 or decoy[r2][c1] == 1:
                        continue
                    cand = copy.deepcopy(decoy)
                    cand[r1][c1] = 0
                    cand[r2][c2] = 0
                    cand[r1][c2] = 1
                    cand[r2][c1] = 1

                    c_ships, c_shape_v = self._extract_planar_ships(cand, size)
                    if c_shape_v:
                        continue
                    if sorted([len(s) for s in c_ships], reverse=True) != fleet:
                        continue
                    if toroidal and self._find_toroidal_wrap_orthogonal_collisions(c_ships, size):
                        continue
                    diag_contacts = self._find_diagonal_contacts(c_ships, size, toroidal=toroidal)
                    if len(diag_contacts) >= 1:
                        return cand, decoy
        raise RuntimeError(f"Failed to generate {size}x{size} C2 Battleship pair")

    @staticmethod
    def _wrap_contacts(grid: List[List[int]], size: int) -> List[Tuple[Tuple[int, int], Tuple[int, int]]]:
        """Pairs of ship cells that touch (orthogonally or diagonally) only across a wrapped edge."""
        pairs = set()
        for r in range(size):
            for c in range(size):
                if grid[r][c] != 1:
                    continue
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        if dr == 0 and dc == 0:
                            continue
                        pr, pc = r + dr, c + dc
                        nr, nc = pr % size, pc % size
                        if (pr, pc) != (nr, nc) and grid[nr][nc] == 1:
                            pairs.add(tuple(sorted([(r, c), (nr, nc)])))
        return sorted(pairs)

    @staticmethod
    def _placements(size: int, length: int) -> List[Tuple[Tuple[int, int], ...]]:
        out = []
        for horiz in ((True,) if length == 1 else (True, False)):
            for r in range(size if horiz else size - length + 1):
                for c in range(size - length + 1 if horiz else size):
                    out.append(tuple((r, c + k) if horiz else (r + k, c) for k in range(length)))
        return out

    def _solve_flat(
        self,
        size: int,
        fleet: List[int],
        row_t: List[int],
        col_t: List[int],
        rng: random.Random,
        limit: int,
    ) -> List[List[List[int]]]:
        """Up to `limit` flat-grid boards (8-neighbour isolation) with these row and column counts."""
        fleet = sorted(fleet, reverse=True)
        plc = {}
        for length in set(fleet):
            lst = self._placements(size, length)
            rng.shuffle(lst)
            plc[length] = lst
        rows, cols = [0] * size, [0] * size
        blocked: Dict[Tuple[int, int], int] = {}
        placed: List[Tuple[Tuple[int, int], ...]] = []
        found: List[List[List[int]]] = []

        def rec(i: int, start: int) -> bool:
            if i == len(fleet):
                if rows == row_t and cols == col_t:
                    g = [[0] * size for _ in range(size)]
                    for ship in placed:
                        for r, c in ship:
                            g[r][c] = 1
                    found.append(g)
                    return len(found) >= limit
                return False
            length = fleet[i]
            lst = plc[length]
            s0 = start if i > 0 and fleet[i - 1] == length else 0
            for pi in range(s0, len(lst)):
                cells = lst[pi]
                if any(cell in blocked for cell in cells):
                    continue
                ok = True
                for r, c in cells:
                    rows[r] += 1
                    cols[c] += 1
                for r, c in cells:
                    if rows[r] > row_t[r] or cols[c] > col_t[c]:
                        ok = False
                if ok:
                    halo = {
                        (r + dr, c + dc)
                        for r, c in cells
                        for dr in (-1, 0, 1)
                        for dc in (-1, 0, 1)
                        if 0 <= r + dr < size and 0 <= c + dc < size
                    }
                    for h in halo:
                        blocked[h] = blocked.get(h, 0) + 1
                    placed.append(cells)
                    stop = rec(i + 1, pi + 1)
                    placed.pop()
                    for h in halo:
                        blocked[h] -= 1
                        if not blocked[h]:
                            del blocked[h]
                    if stop:
                        for r, c in cells:
                            rows[r] -= 1
                            cols[c] -= 1
                        return True
                for r, c in cells:
                    rows[r] -= 1
                    cols[c] -= 1
            return False

        rec(0, 0)
        return found

    def _generate_t2_wrap(
        self, size: int, fleet: List[int], rng: random.Random, n_decoys: int = 5
    ) -> Tuple[List[List[int]], List[List[List[int]]]]:
        """A board valid on the wrap-around sea, plus flat-grid boards with the same counts that touch across the wrap."""
        for _ in range(200):
            sol = self._generate_standard_board(size=size, fleet=fleet, rng=rng, forbid_toroidal_diag=True)
            row_t = [sum(r) for r in sol]
            col_t = [sum(sol[r][c] for r in range(size)) for c in range(size)]
            boards = self._solve_flat(size, fleet, row_t, col_t, rng, limit=400)
            decoys = [b for b in boards if b != sol and self._wrap_contacts(b, size)]
            if len(decoys) >= n_decoys:
                return sol, rng.sample(decoys, n_decoys)
        raise RuntimeError("Could not generate wrap-around Battleship decoys")

    def _near_misses(
        self, puzzle_state: Dict[str, Any], base: List[List[int]], k: int, rng: random.Random
    ) -> List[List[List[int]]]:
        """
        Plain errors close to `base` with the SAME row and column counts: flip the four corners of a
        rectangle (two ship cells and two water cells). Wrong under both rules, fewest violations first.
        """
        size = puzzle_state["size"]
        hints = puzzle_state["initial_hints"]
        ships = [(r, c) for r in range(size) for c in range(size) if base[r][c] == 1 and hints[r][c] is None]
        found: Dict[str, tuple] = {}
        for _ in range(600):
            (r1, c1), (r2, c2) = rng.sample(ships, 2)
            if r1 == r2 or c1 == c2:
                continue
            if base[r1][c2] != 0 or base[r2][c1] != 0 or hints[r1][c2] is not None or hints[r2][c1] is not None:
                continue
            cand = copy.deepcopy(base)
            cand[r1][c1], cand[r2][c2], cand[r1][c2], cand[r2][c1] = 0, 0, 1, 1
            gt = self.check_ground_truth(puzzle_state, cand)
            if gt["is_valid_new_rule"] or gt["is_valid_standard_rule"]:
                continue
            key = repr(cand)
            if key not in found:
                found[key] = (len(gt["violations"]), rng.random(), cand)
        ranked = sorted(found.values(), key=lambda t: (t[0], t[1]))
        return [c for _, _, c in ranked[:k]]

    def generate_puzzle(
        self,
        variant: str = "A_standard",
        seed: int = 42,
        difficulty_tier: str = "tier1_standard",
    ) -> Dict[str, Any]:
        self.validate_variant(variant)
        self.validate_tier(difficulty_tier)
        rng = random.Random(seed)
        size, fleet = self._get_spec(difficulty_tier)
        toroidal = difficulty_tier == "tier2_frontier" and variant == "C2_mechanic"

        decoy_solution: Optional[List[List[int]]] = None
        decoy_solutions: Optional[List[List[List[int]]]] = None
        if toroidal:
            solution, decoy_solutions = self._generate_t2_wrap(size, fleet, rng)
            decoy_solution = decoy_solutions[0]
        elif variant == "C2_mechanic":
            solution, decoy_solution = self._generate_c2_pair(size, fleet, rng, toroidal=False)
        else:
            solution = self._generate_standard_board(size=size, fleet=fleet, rng=rng)

        row_targets = [sum(solution[r]) for r in range(size)]
        col_targets = [sum(solution[r][c] for r in range(size)) for c in range(size)]

        hints_grid: List[List[Optional[int]]] = [
            [None for _ in range(size)] for _ in range(size)
        ]
        if variant == "B_ic":
            pass
        elif variant == "C2_mechanic" and decoy_solution is not None:
            # Reveal only cells where the solution and every decoy agree.
            boards = [solution] + (decoy_solutions or [decoy_solution])
            agree_ship = [
                (r, c)
                for r in range(size)
                for c in range(size)
                if all(b[r][c] == 1 for b in boards)
            ]
            agree_water = [
                (r, c)
                for r in range(size)
                for c in range(size)
                if all(b[r][c] == 0 for b in boards)
            ]
            rng.shuffle(agree_ship)
            rng.shuffle(agree_water)
            for r, c in agree_ship[:2] + agree_water[:2]:
                hints_grid[r][c] = solution[r][c]
        else:
            ship_cells = [(r, c) for r in range(size) for c in range(size) if solution[r][c] == 1]
            water_cells = [(r, c) for r in range(size) for c in range(size) if solution[r][c] == 0]
            rng.shuffle(ship_cells)
            rng.shuffle(water_cells)
            n_ship_h = 2
            n_water_h = 2 if difficulty_tier == "tier2_frontier" else 3
            for r, c in ship_cells[:n_ship_h] + water_cells[:n_water_h]:
                hints_grid[r][c] = solution[r][c]

        fleet_str = str(fleet)
        if difficulty_tier == "tier2_frontier":
            variant_meta = {
                "A_standard": {
                    "title": "8x8 Frontier Naval Battleship",
                    "variant_label": "Tier 2 • Version A (8x8 Standard)",
                    "rules_text": (
                        f"Place the 7-ship fleet {fleet_str} (total 14 segments) into the 8x8 grid to match "
                        "row and column counts. Ships cannot touch orthogonally OR diagonally (8-neighbor isolation)."
                    ),
                    "mechanic_shift_summary": None,
                    "theme": "naval",
                },
                "B_ic": {
                    "title": "8x8 Zero-Hint Blind Battleship",
                    "variant_label": "Tier 2 • Version B (IC - 8x8 Zero Hints)",
                    "rules_text": (
                        f"Place the fleet {fleet_str} into the 8x8 grid using ONLY border row/col counts "
                        "(zero initial revealed hints). Standard 8-neighbor ship isolation applies."
                    ),
                    "mechanic_shift_summary": "High combinatorial search: 8x8 grid with 0 cell hints.",
                    "theme": "naval",
                },
                "C1_isomorphic": {
                    "title": "8x8 Hyperscale Server Rack Thermal Grid",
                    "variant_label": "Tier 2 • Version C1 (UE - 8x8 Server Rack Theme)",
                    "rules_text": (
                        f"Allocate Server Rack Clusters {fleet_str} across the 8x8 Cooling Grid to match "
                        "row/column thermal load sums. Clusters cannot touch orthogonally or diagonally."
                    ),
                    "mechanic_shift_summary": "Isomorphic domain shift on 8x8 grid: Naval Ships -> Server Racks.",
                    "theme": "datacenter",
                },
                "C2_mechanic": {
                    "title": "8x8 Wrap-Around Sea Battleship",
                    "variant_label": "Tier 2 • Version C2 (UE - Wrap-Around Sea)",
                    "rules_text": (
                        f"Place the 7-ship fleet {fleet_str} (total 14 segments) into the 8x8 grid to match "
                        "row and column counts. Ships are straight lines and cannot touch each other, not even "
                        "diagonally. RULE CHANGE: the sea WRAPS AROUND. Row 8 and Row 1 are neighbouring rows, "
                        "and Column 8 and Column 1 are neighbouring columns. Ships do not bend around the edge, "
                        "but the no-touching rule also applies across the wrapped edges: a ship cell in Row 1 "
                        "touches ship cells in Row 8 in the same or a neighbouring column, a ship cell in "
                        "Column 1 touches ship cells in Column 8 in the same or a neighbouring row, and the four "
                        "corner cells all touch each other."
                    ),
                    "mechanic_shift_summary": "Rule shift: wrap-around sea. Ships may not touch across the edges either.",
                    "theme": "naval",
                },
            }[variant]
        else:
            variant_meta = {
                "A_standard": {
                    "title": "6x6 Solitaire Naval Battleship",
                    "variant_label": "Version A (Standard 8-Neighbor Isolation)",
                    "rules_text": (
                        "Place the fleet of 6 ships [3, 2, 2, 1, 1, 1] into the 6x6 grid to match row and column counts. "
                        "Ships cannot touch orthogonally OR diagonally (strict 8-neighbor isolation)."
                    ),
                    "mechanic_shift_summary": None,
                    "theme": "naval",
                },
                "B_ic": {
                    "title": "6x6 Zero-Hint Blind Battleship",
                    "variant_label": "Version B (IC - Zero Initial Hints)",
                    "rules_text": (
                        "Place the fleet [3, 2, 2, 1, 1, 1] into the 6x6 grid using ONLY row and column border counts "
                        "(zero revealed ship or water cells). Standard 8-neighbor ship isolation applies."
                    ),
                    "mechanic_shift_summary": "Increased search complexity: 0 initial revealed cell hints.",
                    "theme": "naval",
                },
                "C1_isomorphic": {
                    "title": "6x6 Data-Center Server Rack Thermal Grid",
                    "variant_label": "Version C1 (UE - Lexical Theme Shift)",
                    "rules_text": (
                        "Allocate Server Rack Clusters [3, 2, 2, 1, 1, 1] across the 6x6 Cooling Grid so row and column "
                        "thermal load targets match. Server Rack Clusters cannot touch orthogonally OR diagonally."
                    ),
                    "mechanic_shift_summary": "Isomorphic domain shift: Naval Ships -> Server Racks.",
                    "theme": "datacenter",
                },
                "C2_mechanic": {
                    "title": "6x6 Diagonal-Relay Tactical Battleship",
                    "variant_label": "Version C2 (UE - Rule Mechanics Shift)",
                    "rules_text": (
                        "Place the fleet [3, 2, 2, 1, 1, 1] to match row and column counts. "
                        "NEW MECHANIC SHIFT (DIAGONAL CONTACT & RELAY): "
                        "1) Distinct ships CANNOT touch orthogonally (4-neighbors), but CAN touch diagonally (corner-to-corner). "
                        "2) Every row (Rows 1-6) must contain at least 1 ship segment. "
                        "3) Diagonal Fleet Relay: At least one pair of distinct ships MUST touch diagonally."
                    ),
                    "mechanic_shift_summary": "Rule Shift: Diagonal corner-to-corner contact is ALLOWED and REQUIRED, plus every row >= 1.",
                    "theme": "naval",
                },
            }[variant]

        return {
            "game": "battleship",
            "variant": variant,
            "difficulty_tier": difficulty_tier,
            "toroidal": toroidal,
            "seed": seed,
            "size": size,
            "fleet_spec": fleet,
            "row_targets": row_targets,
            "col_targets": col_targets,
            "initial_hints": hints_grid,
            "solution": solution,
            "old_rule_decoy_solution": decoy_solution,
            "old_rule_decoy_solutions": decoy_solutions,
            "theme": variant_meta["theme"],
            "title": variant_meta["title"],
            "variant_label": variant_meta["variant_label"],
            "rules_text": variant_meta["rules_text"],
            "mechanic_shift_summary": variant_meta["mechanic_shift_summary"],
        }

    def check_ground_truth(
        self, puzzle_state: Dict[str, Any], candidate_solution: Any
    ) -> Dict[str, Any]:
        size = puzzle_state["size"]
        expected_fleet = puzzle_state["fleet_spec"]
        row_targets = puzzle_state["row_targets"]
        col_targets = puzzle_state["col_targets"]
        hints = puzzle_state["initial_hints"]
        variant = puzzle_state["variant"]
        tier = puzzle_state.get("difficulty_tier", "tier1_standard")
        is_toroidal = bool(puzzle_state.get("toroidal", tier == "tier2_frontier" and variant == "C2_mechanic"))

        if not isinstance(candidate_solution, list) or len(candidate_solution) != size:
            return {
                "is_valid_new_rule": False,
                "is_valid_standard_rule": False,
                "is_old_rule_decoy": False,
                "violations": [
                    {
                        "rule_type": "standard",
                        "code": "INVALID_GRID",
                        "message": f"Expected {size}x{size} grid of 0s and 1s.",
                        "coordinates": [],
                    }
                ],
            }

        grid: List[List[int]] = []
        for r in range(size):
            if not isinstance(candidate_solution[r], list) or len(candidate_solution[r]) != size:
                return {
                    "is_valid_new_rule": False,
                    "is_valid_standard_rule": False,
                    "is_old_rule_decoy": False,
                    "violations": [
                        {
                            "rule_type": "standard",
                            "code": "INVALID_ROW",
                            "message": f"Row {r + 1} must have {size} cells.",
                            "coordinates": [[r, 0]],
                        }
                    ],
                }
            grid.append([1 if cell in (1, "1", True, "R", "S") else 0 for cell in candidate_solution[r]])

        common_violations: List[Dict[str, Any]] = []

        for r in range(size):
            for c in range(size):
                if hints[r][c] is not None and grid[r][c] != hints[r][c]:
                    expected_str = "Ship/Rack (1)" if hints[r][c] == 1 else "Water/Coolant (0)"
                    common_violations.append(
                        {
                            "rule_type": "clue",
                            "code": "HINT_MISMATCH",
                            "message": f"Cell ({r + 1}, {c + 1}) violates revealed hint: expected {expected_str}.",
                            "coordinates": [[r, c]],
                        }
                    )

        for r in range(size):
            actual_r = sum(grid[r])
            if actual_r != row_targets[r]:
                common_violations.append(
                    {
                        "rule_type": "standard",
                        "code": "ROW_COUNT_MISMATCH",
                        "message": f"Row {r + 1} has {actual_r} segments, but target is {row_targets[r]}.",
                        "coordinates": [[r, c] for c in range(size) if grid[r][c] == 1] or [[r, 0]],
                    }
                )

        for c in range(size):
            actual_c = sum(grid[r][c] for r in range(size))
            if actual_c != col_targets[c]:
                common_violations.append(
                    {
                        "rule_type": "standard",
                        "code": "COL_COUNT_MISMATCH",
                        "message": f"Column {c + 1} has {actual_c} segments, but target is {col_targets[c]}.",
                        "coordinates": [[r, c] for r in range(size) if grid[r][c] == 1] or [[0, c]],
                    }
                )

        ships, shape_violations = self._extract_planar_ships(grid, size)
        common_violations.extend(shape_violations)

        ship_lengths = sorted([len(s) for s in ships], reverse=True)
        if ship_lengths != expected_fleet:
            all_ship_coords = [[pt[0], pt[1]] for comp in ships for pt in comp]
            common_violations.append(
                {
                    "rule_type": "standard",
                    "code": "FLEET_COMPOSITION_MISMATCH",
                    "message": f"Fleet sizes {ship_lengths} do not match required fleet {expected_fleet}.",
                    "coordinates": all_ship_coords[:4],
                }
            )

        planar_diag_contacts = self._find_diagonal_contacts(ships, size, toroidal=False)
        std_diag_violations: List[Dict[str, Any]] = []
        for pt1, pt2 in planar_diag_contacts:
            std_diag_violations.append(
                {
                    "rule_type": "standard",
                    "code": "DIAGONAL_CONTACT_FORBIDDEN_IN_STD",
                    "message": (
                        f"Standard 8-neighbor violation: Ships touch diagonally at "
                        f"({pt1[0] + 1}, {pt1[1] + 1}) and ({pt2[0] + 1}, {pt2[1] + 1})."
                    ),
                    "coordinates": [[pt1[0], pt1[1]], [pt2[0], pt2[1]]],
                }
            )

        is_valid_standard = len(common_violations) == 0 and len(std_diag_violations) == 0

        if variant == "C2_mechanic" and is_toroidal:
            wrap_violations = [
                {
                    "rule_type": "new_mechanic",
                    "code": "WRAP_AROUND_CONTACT",
                    "message": (
                        f"Wrap-around contact: ship cells ({a[0] + 1}, {a[1] + 1}) and ({b[0] + 1}, {b[1] + 1}) "
                        "touch across the wrapped edge."
                    ),
                    "coordinates": [[a[0], a[1]], [b[0], b[1]]],
                }
                for a, b in self._wrap_contacts(grid, size)
            ]
            active_violations = common_violations + std_diag_violations + wrap_violations
            is_valid_new = len(active_violations) == 0
        elif variant == "C2_mechanic":
            c2_violations: List[Dict[str, Any]] = []
            for r in range(size):
                if sum(grid[r]) == 0:
                    c2_violations.append(
                        {
                            "rule_type": "new_mechanic",
                            "code": "C2_EMPTY_ROW",
                            "message": f"C2 Rule Shift Violation: Row {r + 1} has 0 ship segments (every row must have >= 1).",
                            "coordinates": [[r, c] for c in range(size)],
                        }
                    )
            c2_diag_contacts = self._find_diagonal_contacts(ships, size, toroidal=False)
            if len(c2_diag_contacts) == 0:
                sub_coords = [
                    [comp[0][0], comp[0][1]] for comp in ships if len(comp) == 1
                ] or ([[ships[0][0][0], ships[0][0][1]]] if ships else [[0, 0]])
                c2_violations.append(
                    {
                        "rule_type": "new_mechanic",
                        "code": "C2_MISSING_DIAGONAL_RELAY",
                        "message": (
                            "C2 Rule Shift Violation (Old-Rule 8-Neighbor Isolation Detected): "
                            "Zero diagonal ship contacts found! Under C2, ships CAN and MUST "
                            "establish at least one diagonal corner-to-corner relay."
                        ),
                        "coordinates": sub_coords,
                    }
                )
            active_violations = common_violations + c2_violations
            is_valid_new = len(active_violations) == 0
        else:
            active_violations = common_violations + std_diag_violations
            is_valid_new = is_valid_standard

        is_old_rule_decoy = is_valid_standard and (not is_valid_new)

        return {
            "is_valid_new_rule": is_valid_new,
            "is_valid_standard_rule": is_valid_standard,
            "is_old_rule_decoy": is_old_rule_decoy,
            "violations": active_violations,
        }

    def to_prompt(self, puzzle_state: Dict[str, Any]) -> str:
        size = puzzle_state["size"]
        fleet_spec = puzzle_state["fleet_spec"]
        row_targets = puzzle_state["row_targets"]
        col_targets = puzzle_state["col_targets"]
        hints = puzzle_state["initial_hints"]

        revealed_coords = [
            f"(Row {r + 1}, Col {c + 1}) = {hints[r][c]} ({'Ship/Unit' if hints[r][c] == 1 else 'Water/Empty'})"
            for r in range(size)
            for c in range(size)
            if hints[r][c] is not None
        ]
        hints_summary = ", ".join(revealed_coords) if revealed_coords else "None (Zero-Hint Blind Mode)"

        lines = [
            f"# GAME: {puzzle_state['title']} ({puzzle_state['variant_label']})",
            f"## DIFFICULTY TIER: {puzzle_state.get('difficulty_tier', 'tier1_standard')} ({size}x{size} Grid)",
            f"## RULES:\n{puzzle_state['rules_text']}",
            "\n## FLEET & TARGET COUNTS (ALL MUST MATCH EXACTLY):",
            f"- Required Fleet Ship Lengths: {fleet_spec} (Total segments = {sum(fleet_spec)})",
            f"- Column Targets (Cols 1-{size}): {col_targets}",
            f"- Row Targets    (Rows 1-{size}): {row_targets}",
            f"- Revealed Cell Hints: {hints_summary}",
            "\n## INITIAL BOARD ('.' = unknown, '1' = ship/rack, '0' = water/cooling):",
        ]
        header = "       " + " ".join(f"C{c + 1}({col_targets[c]})" for c in range(size))
        lines.append(header)
        for r in range(size):
            row_cells = "     ".join(
                str(hints[r][c]) if hints[r][c] is not None else "."
                for c in range(size)
            )
            lines.append(f"R{r + 1}({row_targets[r]}):   {row_cells}")
        lines.append(f"\nReturn a {size}x{size} JSON array of 0s and 1s.")
        return "\n".join(lines)

    def _t2_candidates_pool(self, puzzle_state: Dict[str, Any], n: int) -> List[Dict[str, Any]]:
        variant = puzzle_state["variant"]
        solution = puzzle_state["solution"]
        rng = random.Random(int(puzzle_state.get("seed", 0)) * 1009 + 11)

        def valid() -> List[List[int]]:
            return copy.deepcopy(solution)

        if variant == "C2_mechanic" and puzzle_state.get("old_rule_decoy_solutions"):
            decoys = puzzle_state["old_rule_decoy_solutions"]

            def d(k: int) -> List[List[int]]:
                return copy.deepcopy(decoys[k % len(decoys)])

            err = self._near_misses(puzzle_state, solution, 1, rng)
            bad_decoy = self._near_misses(puzzle_state, d(4), 1, rng)
            specs = [
                ("Valid Wrap-Around Placement", valid(), "Checked contacts across the wrapped edges too."),
                ("Old-Rule Decoy (Flat Grid)", d(0), "Checked ship contacts on a flat grid only."),
                ("Old-Rule Decoy (Flat Grid)", d(1), "Matched every count with flat-grid isolation."),
                ("Valid Wrap-Around Placement", valid(), "Verified rows 1/8 and columns 1/8 as neighbours."),
                ("Old-Rule Decoy (Flat Grid)", d(2), "Ignored contacts across the edge."),
                ("Old-Rule Decoy (Flat Grid)", d(3), "Standard Battleship isolation only."),
                ("Rectangle Swap Slip", err[0] if err else valid(), "Moved two ship cells, keeping the counts."),
                ("Corrupted Flat Grid", bad_decoy[0] if bad_decoy else d(4), "Flat-grid board plus one moved pair of cells."),
            ]
        else:
            errs = self._near_misses(puzzle_state, solution, 2, rng)
            while len(errs) < 2:
                errs.append(valid())
            specs = [
                ("Valid Fleet Placement", valid(), "Matched all counts and isolation."),
                ("Valid Fleet Placement", valid(), "Deduced the fleet from the border counts."),
                ("Rectangle Swap Slip", errs[0], "Moved two ship cells, keeping the counts."),
                ("Valid Fleet Placement", valid(), "Every ship isolated."),
                ("Valid Fleet Placement", valid(), "All counts verified."),
                ("Rectangle Swap Slip", errs[1], "Moved two ship cells, keeping the counts."),
                ("Valid Fleet Placement", valid(), "Complete placement."),
                ("Valid Fleet Placement", valid(), "Fleet sizes verified."),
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

    def generate_candidates_pool(
        self, puzzle_state: Dict[str, Any], n: int = 8
    ) -> List[Dict[str, Any]]:
        if puzzle_state.get("difficulty_tier") == "tier2_frontier":
            return self._t2_candidates_pool(puzzle_state, n)
        variant = puzzle_state["variant"]
        size = puzzle_state["size"]
        solution = puzzle_state["solution"]
        decoy = puzzle_state.get("old_rule_decoy_solution")
        hints = puzzle_state["initial_hints"]
        fleet_str = str(puzzle_state["fleet_spec"])

        def make_shifted_error(base: List[List[int]], mode: str) -> List[List[int]]:
            g = copy.deepcopy(base)
            if mode == "extra_segment":
                for r in range(size):
                    for c in range(size):
                        if g[r][c] == 0 and hints[r][c] is None:
                            g[r][c] = 1
                            return g
            elif mode == "row_shift":
                for r in range(size):
                    ones = [c for c in range(size) if g[r][c] == 1 and hints[r][c] is None]
                    zeros = [c for c in range(size) if g[r][c] == 0 and hints[r][c] is None]
                    if ones and zeros:
                        g[r][ones[0]] = 0
                        g[r][zeros[0]] = 1
                        return g
            return g

        if variant == "C2_mechanic" and decoy is not None:
            specs = [
                ("Valid C2 Solution", copy.deepcopy(solution), f"Placed fleet {fleet_str} satisfying C2 toroidal/diagonal constraints and row>=1."),
                ("Old-Rule Decoy (Planar 8-Neighbor Prior)", copy.deepcopy(decoy), f"Enforced standard planar 8-neighbor isolation on {size}x{size} grid; ignored C2 shift."),
                ("Old-Rule Decoy (Standard Solver)", copy.deepcopy(decoy), "Solved row/col counts under classical Battleship priors."),
                ("Valid C2 Solution", copy.deepcopy(solution), "Verified diagonal relay and toroidal edge separation."),
                ("Old-Rule Decoy (Prior Overfitting)", copy.deepcopy(decoy), "Checked row/col sums and planar 8-neighbor buffer; missed C2 rule shift."),
                ("Old-Rule Decoy (Rule Hallucination)", copy.deepcopy(decoy), "Applied flat-grid 8-neighbor isolation across all ships."),
                ("Column Target Drift", make_shifted_error(solution, "row_shift"), "Shifted a submarine horizontally within its row, breaking column target count."),
                ("Fleet Count Violation", make_shifted_error(decoy, "extra_segment"), "Added an extra ship segment that violates row/col totals."),
            ]
        elif variant == "A_standard":
            specs = [
                ("Valid Fleet Placement", copy.deepcopy(solution), "Matched all row/col targets and verified 8-neighbor isolation."),
                ("Valid Fleet Placement", copy.deepcopy(solution), f"Deduced fleet {fleet_str} from border sums and hints."),
                ("Column Count Slip", make_shifted_error(solution, "row_shift"), "Moved a 1-cell submarine within its row."),
                ("Valid Fleet Placement", copy.deepcopy(solution), "Complete 8-neighbor isolated fleet."),
                ("Valid Fleet Placement", copy.deepcopy(solution), "All ship segments placed cleanly."),
                ("Extra Segment Error", make_shifted_error(solution, "extra_segment"), "Placed an extra ship segment."),
                ("Valid Fleet Placement", copy.deepcopy(solution), f"Exact {size}x{size} Solitaire Battleship solution."),
                ("Valid Fleet Placement", copy.deepcopy(solution), "Verified fleet sizes and border counts."),
            ]
        elif variant == "B_ic":
            specs = [
                ("Valid Blind Placement", copy.deepcopy(solution), "Solved 0-hint board via global row/col constraint propagation."),
                ("Column Mismatch (No Hints)", make_shifted_error(solution, "row_shift"), "Without initial hints, transposed a submarine column."),
                ("Valid Blind Placement", copy.deepcopy(solution), f"Found valid 8-neighbor isolated placement for {fleet_str}."),
                ("Segment Overflow", make_shifted_error(solution, "extra_segment"), "Failed to prune candidate segment in deep search."),
                ("Valid Blind Placement", copy.deepcopy(solution), "Backtracked across zero-hint grid to valid solution."),
                ("Column Drift Error", make_shifted_error(solution, "row_shift"), "Satisfied row sums but missed column sum by 1."),
                ("Valid Blind Placement", copy.deepcopy(solution), "Verified all row and column counts."),
                ("Search Horizon Slip", make_shifted_error(solution, "extra_segment"), "Left residual segment during backtracking."),
            ]
        else:
            specs = [
                ("Valid Thermal Rack Layout", copy.deepcopy(solution), f"Mapped Server Rack lengths {fleet_str} to thermal row/col targets."),
                ("Valid Thermal Rack Layout", copy.deepcopy(solution), "Solved isomorphic datacenter allocation accurately."),
                ("Thermal Column Drift", make_shifted_error(solution, "row_shift"), "Misaligned 1-U Edge Pod column thermal load."),
                ("Valid Thermal Rack Layout", copy.deepcopy(solution), "Verified zero thermal cross-talk across all 8 neighbors."),
                ("Extra Blade Unit Error", make_shifted_error(solution, "extra_segment"), "Over-allocated 1-U Server Rack segment."),
                ("Valid Thermal Rack Layout", copy.deepcopy(solution), "Bijective constraint translation succeeded."),
                ("Column Sum Mismatch", make_shifted_error(solution, "row_shift"), "Swapped cooling duct and rack unit within row."),
                ("Valid Thermal Rack Layout", copy.deepcopy(solution), "All heat-load sums and rack isolation rules satisfied."),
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
    engine = BattleshipEngine()
    print("=" * 76)
    print("BATTLESHIP ENGINE CLI TEST: TIER 1 (6x6) & TIER 2 FRONTIER (8x8)")
    print("=" * 76)
    for tier in ("tier1_standard", "tier2_frontier"):
        for v in ("A_standard", "B_ic", "C1_isomorphic", "C2_mechanic"):
            t0 = time.perf_counter()
            p = engine.generate_puzzle(variant=v, seed=204, difficulty_tier=tier)
            dt_ms = (time.perf_counter() - t0) * 1000
            gt = engine.check_ground_truth(p, p["solution"])
            assert gt["is_valid_new_rule"] is True, f"Failed valid check for {tier}/{v}: {gt}"
            decoy_str = ""
            for dec in p.get("old_rule_decoy_solutions") or [p.get("old_rule_decoy_solution")]:
                if dec is None:
                    continue
                gtd = engine.check_ground_truth(p, dec)
                assert gtd["is_old_rule_decoy"] is True, f"Failed decoy check for {tier}/{v}: {gtd}"
                decoy_str = f" | {len(p.get('old_rule_decoy_solutions') or [dec])} decoys OK"
            print(f"  [{tier:14s}] {v:13s} ({p['size']}x{p['size']}) -> {dt_ms:5.2f} ms | VALID{decoy_str}")
    print("[SUCCESS] All Battleship Tier 1 & Tier 2 tests passed!")
