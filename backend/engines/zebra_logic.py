"""
Clue semantics, an exact solver and a random puzzle generator for Zebra puzzles.

The same clue can mean two things:
  - row (linear street): House 1 and House N are the two ends and are not neighbours;
  - circle (the C2 rule shift): after House N comes House 1 again, so they are neighbours.

The generator builds a different clue set for every seed and checks with the solver that the
puzzle has exactly one solution. For the circle it also builds "old-rule decoys": assignments
that satisfy every clue when the street is read as a row, but break at least one clue on the circle.
"""
import random
from itertools import combinations
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

Solution = List[Dict[str, Any]]
Clue = Dict[str, Any]

STRONG_TYPES = ("same_house", "imm_right", "two_right", "next_to")
WEAK_TYPES = ("not_next_to", "not_same_house", "not_at_house")


def adjacent(a: int, b: int, n: int, ring: bool) -> bool:
    d = abs(a - b)
    return d == 1 or (ring and d == n - 1)


def steps_right(left: int, right: int, k: int, n: int, ring: bool) -> bool:
    """True if `right` is exactly k houses to the right of `left`."""
    if ring:
        return (left - 1 + k) % n + 1 == right
    return right - left == k


def pos_map(sol: Any) -> Dict[Tuple[str, Any], int]:
    pos: Dict[Tuple[str, Any], int] = {}
    if not isinstance(sol, list):
        return pos
    for idx, h in enumerate(sol):
        if not isinstance(h, dict):
            continue
        for a, v in h.items():
            if a == "house" or not isinstance(v, (str, int, float)):
                continue
            pos.setdefault((a, v), idx + 1)
    return pos


def clue_holds(clue: Clue, sol: Any, pos: Dict, n: int, ring: bool) -> Optional[bool]:
    """Whether `clue` holds for `sol` on a row (ring=False) or a circle (ring=True). None = unknown type."""
    t, p = clue["type"], clue["params"]

    def at(a: str, v: Any) -> Optional[int]:
        return pos.get((a, v))

    def cell(h: int, a: str) -> Any:
        if isinstance(sol, list) and 1 <= h <= len(sol) and isinstance(sol[h - 1], dict):
            return sol[h - 1].get(a)
        return None

    if t == "at_house":
        return cell(p["house"], p["attr"]) == p["val"]
    if t == "not_at_house":
        return cell(p["house"], p["attr"]) != p["val"]
    if t in ("same_house", "not_same_house"):
        a, b = at(p["attr1"], p["val1"]), at(p["attr2"], p["val2"])
        if t == "same_house":
            return a is not None and a == b
        return a is None or b is None or a != b
    if t == "same_house_triple":
        a, b, c = at(p["attr1"], p["val1"]), at(p["attr2"], p["val2"]), at(p["attr3"], p["val3"])
        return a is not None and a == b == c
    if t in ("next_to", "not_next_to"):
        a, b = at(p["attr1"], p["val1"]), at(p["attr2"], p["val2"])
        adj = a is not None and b is not None and adjacent(a, b, n, ring)
        return adj if t == "next_to" else not adj
    if t in ("imm_right", "two_right"):
        k = 1 if t == "imm_right" else 2
        lft, rgt = at(p["attr_left"], p["val_left"]), at(p["attr_right"], p["val_right"])
        return lft is not None and rgt is not None and steps_right(lft, rgt, k, n, ring)
    if t == "left_of_somewhere":
        lft, rgt = at(p["attr_left"], p["val_left"]), at(p["attr_right"], p["val_right"])
        return lft is not None and rgt is not None and lft < rgt
    # Legacy tier-1 C2 clue types: these always use circle geometry.
    if t == "c2_wrap_right":
        last = at(p.get("attr_last") or p.get("attr_h4", "Color"), p.get("val_last") or p.get("val_h4"))
        first = at(p.get("attr_first") or p.get("attr_h1", "Pet"), p.get("val_first") or p.get("val_h1"))
        return last is not None and first is not None and (last % n) + 1 == first
    if t == "c2_wrap_left":
        first, last = at(p["attr_first"], p["val_first"]), at(p["attr_last"], p["val_last"])
        return first is not None and last is not None and ((first - 2) % n) + 1 == last
    if t == "c2_opposite":
        a, b = at(p["attr1"], p["val1"]), at(p["attr2"], p["val2"])
        return a is not None and b is not None and ((a - 1 + n // 2) % n) + 1 == b
    if t == "c2_ccw_2":
        tgt, ref = at(p["attr_target"], p["val_target"]), at(p["attr_ref"], p["val_ref"])
        return tgt is not None and ref is not None and ((ref - 1 - 2) % n) + 1 == tgt
    return None


def clue_houses(clue: Clue, pos: Dict) -> List[int]:
    p = clue["params"]
    houses = [p["house"]] if "house" in p else []
    for key, attr in p.items():
        if key.startswith("attr"):
            h = pos.get((attr, p.get("val" + key[4:])))
            if h is not None:
                houses.append(h)
    return sorted(set(houses)) or [1]


# ---------------------------------------------------------------- solver


def _relation(t: str, n: int, ring: bool) -> Callable[[int, int], bool]:
    if t == "same_house":
        return lambda x, y: x == y
    if t == "not_same_house":
        return lambda x, y: x != y
    if t == "next_to":
        return lambda x, y: adjacent(x, y, n, ring)
    if t == "not_next_to":
        return lambda x, y: not adjacent(x, y, n, ring)
    if t == "imm_right":
        return lambda x, y: steps_right(x, y, 1, n, ring)
    if t == "two_right":
        return lambda x, y: steps_right(x, y, 2, n, ring)
    if t == "left_of_somewhere":
        return lambda x, y: x < y
    raise ValueError(f"Solver does not support clue type {t}")


def count_solutions(
    clues: Sequence[Clue], domains: Dict[str, List[Any]], n: int, ring: bool, limit: int = 2
) -> int:
    """Number of assignments that satisfy every clue (stops counting at `limit`)."""
    return len(solve(clues, domains, n, ring, limit))


def solve(
    clues: Sequence[Clue], domains: Dict[str, List[Any]], n: int, ring: bool, limit: int = 2
) -> List[Solution]:
    """
    Up to `limit` assignments that satisfy every clue.
    Each value has a bitmask of houses it can still be in; clues and "one value per house"
    shrink the masks, and the search branches on the value with the fewest houses left.
    """
    idx: Dict[Tuple[str, Any], int] = {}
    groups: List[List[int]] = []
    for a in domains:
        groups.append([])
        for v in domains[a]:
            idx[(a, v)] = len(idx)
            groups[-1].append(idx[(a, v)])
    m = len(idx)
    group_of = [0] * m
    for gi, g in enumerate(groups):
        for i in g:
            group_of[i] = gi
    full = (1 << n) - 1
    dom = [full] * m
    links: List[List[Tuple[int, List[int]]]] = [[] for _ in range(m)]

    def add_link(x: int, y: int, pred: Callable[[int, int], bool]) -> None:
        fwd, bwd = [0] * n, [0] * n
        for hx in range(n):
            for hy in range(n):
                if pred(hx + 1, hy + 1):
                    fwd[hx] |= 1 << hy
                    bwd[hy] |= 1 << hx
        links[x].append((y, fwd))
        links[y].append((x, bwd))

    for c in clues:
        t, p = c["type"], c["params"]
        if t in ("at_house", "not_at_house"):
            i = idx[(p["attr"], p["val"])]
            bit = 1 << (p["house"] - 1)
            dom[i] &= bit if t == "at_house" else (full & ~bit)
        elif t == "same_house_triple":
            a, b, d = (idx[(p[f"attr{k}"], p[f"val{k}"])] for k in (1, 2, 3))
            add_link(a, b, _relation("same_house", n, ring))
            add_link(b, d, _relation("same_house", n, ring))
        elif t in ("imm_right", "two_right", "left_of_somewhere"):
            add_link(idx[(p["attr_left"], p["val_left"])], idx[(p["attr_right"], p["val_right"])], _relation(t, n, ring))
        else:
            add_link(idx[(p["attr1"], p["val1"])], idx[(p["attr2"], p["val2"])], _relation(t, n, ring))

    def propagate(d: List[int], queue: List[int]) -> bool:
        while True:
            while queue:
                x = queue.pop()
                dx = d[x]
                if dx & (dx - 1) == 0:  # placed: no other value of this attribute may use the house
                    for j in groups[group_of[x]]:
                        if j != x and d[j] & dx:
                            d[j] &= ~dx
                            if not d[j]:
                                return False
                            queue.append(j)
                for y, table in links[x]:
                    allowed, bits = 0, dx
                    while bits:
                        low = bits & -bits
                        allowed |= table[low.bit_length() - 1]
                        bits ^= low
                    ny = d[y] & allowed
                    if ny != d[y]:
                        if not ny:
                            return False
                        d[y] = ny
                        queue.append(y)
            # A house that only one value of an attribute can take must get that value.
            for g in groups:
                for h in range(n):
                    bit = 1 << h
                    holders = [j for j in g if d[j] & bit]
                    if not holders:
                        return False
                    if len(holders) == 1 and d[holders[0]] != bit:
                        d[holders[0]] = bit
                        queue.append(holders[0])
            if not queue:
                return True

    found: List[List[int]] = []

    def search(d: List[int]) -> bool:
        best, best_n = -1, n + 1
        for i in range(m):
            c = d[i].bit_count()
            if 1 < c < best_n:
                best, best_n = i, c
        if best < 0:
            found.append(d)
            return len(found) >= limit
        bits = d[best]
        while bits:
            low = bits & -bits
            bits ^= low
            nd = d[:]
            nd[best] = low
            if propagate(nd, [best]) and search(nd):
                return True
        return False

    d0 = dom[:]
    if any(v == 0 for v in d0) or not propagate(d0, list(range(m))):
        return []
    search(d0)
    items = list(idx)
    out: List[Solution] = []
    for d in found:
        houses: Solution = [{"house": h + 1} for h in range(n)]
        for (a, v), i in zip(items, range(m)):
            houses[d[i].bit_length() - 1][a] = v
        out.append(houses)
    return out


# ---------------------------------------------------------------- generator


def random_solution(domains: Dict[str, List[Any]], n: int, rng: random.Random) -> Solution:
    cols = {a: rng.sample(domains[a], n) for a in domains}
    return [{"house": i + 1, **{a: cols[a][i] for a in domains}} for i in range(n)]


def candidate_clues(sol: Solution, domains: Dict[str, List[Any]], n: int, ring: bool) -> List[Clue]:
    """Every clue (of the supported types) that is true for `sol`."""
    pos = pos_map(sol)
    items = [(a, v) for a in domains for v in domains[a]]
    out: List[Tuple[str, Dict[str, Any]]] = []
    for a, v in items:
        h = pos[(a, v)]
        out.append(("at_house", {"house": h, "attr": a, "val": v}))
        for hh in range(1, n + 1):
            if hh != h:
                out.append(("not_at_house", {"house": hh, "attr": a, "val": v}))
    for (a1, v1), (a2, v2) in combinations(items, 2):
        p1, p2 = pos[(a1, v1)], pos[(a2, v2)]
        pair = {"attr1": a1, "val1": v1, "attr2": a2, "val2": v2}
        if a1 != a2:
            out.append(("same_house" if p1 == p2 else "not_same_house", pair))
        if p1 == p2:
            continue
        out.append(("next_to" if adjacent(p1, p2, n, ring) else "not_next_to", pair))
        for (la, lv, lp), (ra, rv, rp) in (((a1, v1, p1), (a2, v2, p2)), ((a2, v2, p2), (a1, v1, p1))):
            lr = {"attr_left": la, "val_left": lv, "attr_right": ra, "val_right": rv}
            if steps_right(lp, rp, 1, n, ring):
                out.append(("imm_right", lr))
            elif steps_right(lp, rp, 2, n, ring):
                out.append(("two_right", lr))
    return [{"type": t, "params": p} for t, p in out]


def _clue_stream(pool: List[Clue], rng: random.Random, strong_share: float) -> List[Clue]:
    strong = [c for c in pool if c["type"] in STRONG_TYPES]
    weak = [c for c in pool if c["type"] in WEAK_TYPES]
    rng.shuffle(strong)
    rng.shuffle(weak)
    out: List[Clue] = []
    while strong or weak:
        if strong and (not weak or rng.random() < strong_share):
            out.append(strong.pop())
        else:
            out.append(weak.pop())
    return out


def generate(
    domains: Dict[str, List[Any]],
    n: int,
    ring: bool,
    rng: random.Random,
    *,
    n_decoys: int = 5,
    max_anchors: int = 2,
    strong_share: float = 0.7,
    min_clues: int = 16,
    max_attempts: int = 60,
) -> Tuple[Solution, List[Clue], List[Solution]]:
    """
    Returns (solution, clues, decoys). The clues have exactly one solution under the active
    geometry (circle if ring else row).

    For ring=True, clues are only kept while the same clues read as a ROW still have at least
    `n_decoys` other solutions. Those row solutions are the old-rule decoys: a reader who forgets
    that House N and House 1 are neighbours accepts them, but each breaks a clue on the circle.
    """
    def row_alternatives(cs: List[Clue], sol: Solution, limit: int) -> List[Solution]:
        return [s for s in solve(cs, domains, n, False, limit + 1) if s != sol][:limit]

    for _ in range(max_attempts):
        sol = random_solution(domains, n, rng)
        pool = candidate_clues(sol, domains, n, ring)
        anchors = [c for c in pool if c["type"] == "at_house"]
        rng.shuffle(anchors)
        clues = anchors[:max_anchors]
        if ring and len(row_alternatives(clues, sol, n_decoys)) < n_decoys:
            continue
        rest = [c for c in pool if c["type"] != "at_house"]

        unique = False
        for c in _clue_stream(rest, rng, strong_share):
            trial = clues + [c]
            if ring and len(row_alternatives(trial, sol, n_decoys)) < n_decoys:
                continue
            clues = trial
            if len(clues) >= 8 and count_solutions(clues, domains, n, ring) == 1:
                unique = True
                break
        if not unique:
            continue

        # Drop clues that are not needed, but keep at least `min_clues`.
        for c in rng.sample(clues, len(clues)):
            if len(clues) <= min_clues:
                break
            trial = [x for x in clues if x is not c]
            if count_solutions(trial, domains, n, ring) == 1:
                clues = trial
        if len(clues) < min_clues:
            extra = [c for c in pool if c not in clues and c["type"] != "at_house"]
            if ring:
                extra = [c for c in extra if len(row_alternatives(clues + [c], sol, n_decoys)) >= n_decoys]
            clues += rng.sample(extra, min(len(extra), min_clues - len(clues)))

        decoys: List[Solution] = []
        if ring:
            alts = row_alternatives(clues, sol, 200)
            decoys = rng.sample(alts, min(n_decoys, len(alts)))
        rng.shuffle(clues)
        return sol, clues, decoys
    raise RuntimeError("Could not generate a uniquely solvable Zebra puzzle")


def clue_text(clue: Clue, phrase: Callable[[str, Any], str]) -> str:
    t, p = clue["type"], clue["params"]

    def cap(s: str) -> str:
        return s[:1].upper() + s[1:]

    if t == "at_house":
        return f"{cap(phrase(p['attr'], p['val']))} lives in House {p['house']}."
    if t == "not_at_house":
        return f"{cap(phrase(p['attr'], p['val']))} does not live in House {p['house']}."
    if t in ("imm_right", "two_right"):
        lft, rgt = phrase(p["attr_left"], p["val_left"]), phrase(p["attr_right"], p["val_right"])
        gap = "immediately" if t == "imm_right" else "exactly two houses"
        return f"{cap(rgt)} lives {gap} to the right of {lft}."
    x, y = phrase(p["attr1"], p["val1"]), phrase(p["attr2"], p["val2"])
    if t == "same_house":
        return f"{cap(x)} is also {y}."
    if t == "not_same_house":
        return f"{cap(x)} and {y} live in different houses."
    if t == "next_to":
        return f"{cap(x)} lives next to {y}."
    if t == "not_next_to":
        return f"{cap(x)} does not live next to {y}."
    raise ValueError(f"No text for clue type {t}")
