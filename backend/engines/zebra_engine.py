import copy
import random
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

if __name__ == "__main__" and __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engines import zebra_logic
from engines.base_engine import BaseEngine

T2_HOUSES = 6
T2_MIN_CLUES = 26
T2_DECOYS = 5

_T2_PHRASES = {
    "Color": "the person in the {v} house",
    "Pet": "the {v} owner",
    "Drink": "the {v} drinker",
    "Job": "the {v}",
    "Music": "the {v} fan",
}


class ZebraEngine(BaseEngine):
    """
    Standalone ZebraLogic / Einstein's Riddle Engine supporting 2 Difficulty Tiers x 4 Variants:
      - tier1_standard: 4 Houses (1..4) x 3 Attributes (Color, Pet, Drink), 10 fixed-template clues
      - tier2_frontier: 6 Houses x 5 Attributes (Color, Pet, Drink, Job, Music). A new random clue set
        for every seed, checked by an exact solver to have exactly one solution (engines/zebra_logic.py).
        C2_mechanic puts the houses in a circle (House 6 and House 1 are neighbours) and ships
        old-rule decoys: other solutions of the same clues read as a row.
    """

    T1_STANDARD_DOMAINS = {
        "Color": ["Red", "Blue", "Green", "Yellow"],
        "Pet": ["Dog", "Cat", "Bird", "Fish"],
        "Drink": ["Tea", "Coffee", "Milk", "Water"],
    }

    T1_ISO_DOMAINS = {
        "Color": ["Sector-A1", "Sector-B2", "Sector-C3", "Sector-D4"],
        "Pet": ["Protocol-X", "Protocol-Y", "Protocol-Z", "Protocol-W"],
        "Drink": ["Core-Alpha", "Core-Beta", "Core-Gamma", "Core-Delta"],
    }

    T2_STANDARD_DOMAINS = {
        "Color": ["Red", "Blue", "Green", "Yellow", "Purple", "White"],
        "Pet": ["Dog", "Cat", "Bird", "Fish", "Fox", "Horse"],
        "Drink": ["Tea", "Coffee", "Milk", "Water", "Juice", "Cocoa"],
        "Job": ["Doctor", "Pilot", "Chef", "Artist", "Engineer", "Writer"],
        "Music": ["Jazz", "Rock", "Classical", "Pop", "Blues", "Folk"],
    }

    T2_ISO_DOMAINS = {
        "Color": ["Node-01", "Node-02", "Node-03", "Node-04", "Node-05", "Node-06"],
        "Pet": ["Proto-A", "Proto-B", "Proto-C", "Proto-D", "Proto-E", "Proto-F"],
        "Drink": ["Core-1", "Core-2", "Core-3", "Core-4", "Core-5", "Core-6"],
        "Job": ["Role-X1", "Role-X2", "Role-X3", "Role-X4", "Role-X5", "Role-X6"],
        "Music": ["Band-M1", "Band-M2", "Band-M3", "Band-M4", "Band-M5", "Band-M6"],
    }

    def _get_domains_and_labels(
        self, variant: str, difficulty_tier: str
    ) -> tuple[Dict[str, List[str]], Dict[str, str]]:
        is_iso = variant == "C1_isomorphic"
        if difficulty_tier == "tier2_frontier":
            domains = copy.deepcopy(
                self.T2_ISO_DOMAINS if is_iso else self.T2_STANDARD_DOMAINS
            )
            labels = (
                {
                    "Color": "Node",
                    "Pet": "Protocol",
                    "Drink": "Core",
                    "Job": "Role",
                    "Music": "Band",
                }
                if is_iso
                else {
                    "Color": "Color",
                    "Pet": "Pet",
                    "Drink": "Drink",
                    "Job": "Job",
                    "Music": "Music",
                }
            )
            return domains, labels
        else:
            domains = copy.deepcopy(
                self.T1_ISO_DOMAINS if is_iso else self.T1_STANDARD_DOMAINS
            )
            labels = (
                {"Color": "Sector", "Pet": "Protocol", "Drink": "Core"}
                if is_iso
                else {"Color": "Color", "Pet": "Pet", "Drink": "Drink"}
            )
            return domains, labels

    @staticmethod
    def _mk_clue(
        cid: int,
        ctype: str,
        scope: str,
        params: Dict[str, Any],
        text: str,
    ) -> Dict[str, Any]:
        return {
            "id": cid,
            "type": ctype,
            "rule_scope": scope,
            "params": params,
            "rule": {"op": ctype, "scope": scope, **params},
            "text": text,
        }

    def _build_t1_clues(
        self, houses: List[Dict[str, Any]], variant: str
    ) -> List[Dict[str, Any]]:
        h1, h2, h3, h4 = houses[0], houses[1], houses[2], houses[3]
        is_iso = variant == "C1_isomorphic"
        mk = self._mk_clue

        def fmt_same(a1: str, v1: str, a2: str, v2: str) -> str:
            if is_iso:
                return f"The node assigned {v1} operates with {v2}."
            phrase_map = {
                ("Color", "Drink"): f"The person in the {v1} house drinks {v2}.",
                ("Color", "Pet"): f"The person in the {v1} house owns the {v2}.",
                ("Pet", "Drink"): f"The {v1} owner drinks {v2}.",
            }
            return phrase_map.get((a1, a2), f"The resident with {v1} also has {v2}.")

        if variant in ("A_standard", "C1_isomorphic"):
            return [
                mk(1, "at_house", "standard", {"house": 1, "attr": "Color", "val": h1["Color"]}, f"Node 1 has Sector = {h1['Color']}." if is_iso else f"House 1 has Color = {h1['Color']} (far left)."),
                mk(2, "same_house", "standard", {"attr1": "Color", "val1": h1["Color"], "attr2": "Drink", "val2": h1["Drink"]}, fmt_same("Color", h1["Color"], "Drink", h1["Drink"])),
                mk(3, "imm_right", "standard", {"attr_left": "Color", "val_left": h1["Color"], "attr_right": "Color", "val_right": h2["Color"]}, f"The {h2['Color']} node is immediately to the right of {h1['Color']}." if is_iso else f"The {h2['Color']} house is immediately to the right of the {h1['Color']} house."),
                mk(4, "same_house", "standard", {"attr1": "Color", "val1": h2["Color"], "attr2": "Pet", "val2": h2["Pet"]}, fmt_same("Color", h2["Color"], "Pet", h2["Pet"])),
                mk(5, "imm_right", "standard", {"attr_left": "Pet", "val_left": h2["Pet"], "attr_right": "Color", "val_right": h3["Color"]}, f"The {h3['Color']} node is immediately to the right of {h2['Pet']}." if is_iso else f"The {h3['Color']} house is immediately to the right of the {h2['Pet']} owner."),
                mk(6, "same_house", "standard", {"attr1": "Color", "val1": h3["Color"], "attr2": "Drink", "val2": h3["Drink"]}, fmt_same("Color", h3["Color"], "Drink", h3["Drink"])),
                mk(7, "same_house", "standard", {"attr1": "Color", "val1": h4["Color"], "attr2": "Pet", "val2": h4["Pet"]}, fmt_same("Color", h4["Color"], "Pet", h4["Pet"])),
                mk(8, "imm_right", "standard", {"attr_left": "Pet", "val_left": h1["Pet"], "attr_right": "Drink", "val_right": h2["Drink"]}, f"The {h2['Drink']} unit is immediately to the right of {h1['Pet']}." if is_iso else f"The person who drinks {h2['Drink']} lives immediately to the right of the {h1['Pet']} owner."),
                mk(9, "same_house", "standard", {"attr1": "Pet", "val1": h3["Pet"], "attr2": "Drink", "val2": h3["Drink"]}, fmt_same("Pet", h3["Pet"], "Drink", h3["Drink"])),
                mk(10, "not_next_to", "standard", {"attr1": "Color", "val1": h1["Color"], "attr2": "Pet", "val2": h4["Pet"]}, f"The {h1['Color']} node is NOT next to {h4['Pet']}." if is_iso else f"The {h4['Pet']} owner does NOT live next to the {h1['Color']} house."),
            ]
        elif variant == "B_ic":
            return [
                mk(1, "at_house", "standard", {"house": 2, "attr": "Drink", "val": h2["Drink"]}, f"The person living in House 2 drinks {h2['Drink']}."),
                mk(2, "next_to", "standard", {"attr1": "Color", "val1": h1["Color"], "attr2": "Drink", "val2": h2["Drink"]}, f"The {h1['Color']} house is next to the house where they drink {h2['Drink']}."),
                mk(3, "imm_right", "standard", {"attr_left": "Color", "val_left": h2["Color"], "attr_right": "Color", "val_right": h3["Color"]}, f"The {h3['Color']} house is immediately to the right of the {h2['Color']} house."),
                mk(4, "next_to", "standard", {"attr1": "Pet", "val1": h3["Pet"], "attr2": "Color", "val2": h4["Color"]}, f"The {h3['Pet']} owner lives next to the {h4['Color']} house."),
                mk(5, "same_house", "standard", {"attr1": "Color", "val1": h1["Color"], "attr2": "Pet", "val2": h1["Pet"]}, fmt_same("Color", h1["Color"], "Pet", h1["Pet"])),
                mk(6, "same_house", "standard", {"attr1": "Color", "val1": h2["Color"], "attr2": "Pet", "val2": h2["Pet"]}, fmt_same("Color", h2["Color"], "Pet", h2["Pet"])),
                mk(7, "same_house", "standard", {"attr1": "Color", "val1": h3["Color"], "attr2": "Drink", "val2": h3["Drink"]}, fmt_same("Color", h3["Color"], "Drink", h3["Drink"])),
                mk(8, "same_house", "standard", {"attr1": "Color", "val1": h4["Color"], "attr2": "Drink", "val2": h4["Drink"]}, fmt_same("Color", h4["Color"], "Drink", h4["Drink"])),
                mk(9, "imm_right", "standard", {"attr_left": "Pet", "val_left": h1["Pet"], "attr_right": "Pet", "val_right": h2["Pet"]}, f"The {h2['Pet']} owner lives immediately to the right of the {h1['Pet']} owner."),
                mk(10, "not_next_to", "standard", {"attr1": "Color", "val1": h1["Color"], "attr2": "Color", "val2": h3["Color"]}, f"The {h1['Color']} house is NOT next to the {h3['Color']} house."),
            ]
        else:
            return [
                mk(1, "at_house", "standard", {"house": 2, "attr": "Color", "val": h2["Color"]}, f"House 2 has Color = {h2['Color']}."),
                mk(2, "at_house", "standard", {"house": 3, "attr": "Color", "val": h3["Color"]}, f"House 3 has Color = {h3['Color']}."),
                mk(3, "same_house", "standard", {"attr1": "Color", "val1": h1["Color"], "attr2": "Pet", "val2": h1["Pet"]}, fmt_same("Color", h1["Color"], "Pet", h1["Pet"])),
                mk(4, "same_house", "standard", {"attr1": "Color", "val1": h1["Color"], "attr2": "Drink", "val2": h1["Drink"]}, fmt_same("Color", h1["Color"], "Drink", h1["Drink"])),
                mk(5, "same_house", "standard", {"attr1": "Color", "val1": h2["Color"], "attr2": "Pet", "val2": h2["Pet"]}, fmt_same("Color", h2["Color"], "Pet", h2["Pet"])),
                mk(6, "same_house", "standard", {"attr1": "Color", "val1": h2["Color"], "attr2": "Drink", "val2": h2["Drink"]}, fmt_same("Color", h2["Color"], "Drink", h2["Drink"])),
                mk(7, "same_house", "standard", {"attr1": "Color", "val1": h3["Color"], "attr2": "Pet", "val2": h3["Pet"]}, fmt_same("Color", h3["Color"], "Pet", h3["Pet"])),
                mk(8, "same_house", "standard", {"attr1": "Color", "val1": h3["Color"], "attr2": "Drink", "val2": h3["Drink"]}, fmt_same("Color", h3["Color"], "Drink", h3["Drink"])),
                mk(9, "same_house", "standard", {"attr1": "Color", "val1": h4["Color"], "attr2": "Pet", "val2": h4["Pet"]}, fmt_same("Color", h4["Color"], "Pet", h4["Pet"])),
                mk(10, "c2_wrap_right", "new_mechanic", {"attr_last": "Color", "val_last": h4["Color"], "attr_first": "Pet", "val_first": h1["Pet"]}, f"The {h1['Pet']} owner lives immediately clockwise (right) of the {h4['Color']} house."),
            ]

    T2_META = {
        "A_standard": {
            "title": "6-House x 5-Attribute Zebra Puzzle",
            "variant_label": "Tier 2 - Version A (Houses in a Row)",
            "rules_text": (
                "Six houses numbered 1 to 6 stand in a row from left to right. 'To the right' means a higher "
                "house number and 'next to' means directly beside. House 1 and House 6 are the two ends of the "
                "row, so they are not neighbours. Each house has exactly one value of every attribute, and every "
                "value is used exactly once."
            ),
            "mechanic_shift_summary": None,
            "topology": "linear",
        },
        "B_ic": {
            "title": "6-House x 5-Attribute Zebra Puzzle (Indirect Clues)",
            "variant_label": "Tier 2 - Version B (IC - Indirect and Negative Clues)",
            "rules_text": (
                "Six houses numbered 1 to 6 stand in a row from left to right. 'To the right' means a higher "
                "house number and 'next to' means directly beside. House 1 and House 6 are the two ends of the "
                "row, so they are not neighbours. No clue names a house directly; many clues are negative. Each "
                "house has exactly one value of every attribute, and every value is used exactly once."
            ),
            "mechanic_shift_summary": "Indirect clues: no direct house anchors, more negative clues.",
            "topology": "linear",
        },
        "C1_isomorphic": {
            "title": "6-House x 5-Attribute Zebra Puzzle (Abstract Tokens)",
            "variant_label": "Tier 2 - Version C1 (UE - Abstract Token Names)",
            "rules_text": (
                "Six houses numbered 1 to 6 stand in a row from left to right. 'To the right' means a higher "
                "house number and 'next to' means directly beside. House 1 and House 6 are the two ends of the "
                "row, so they are not neighbours. Attribute values are abstract tokens. Each house has exactly "
                "one value of every attribute, and every value is used exactly once."
            ),
            "mechanic_shift_summary": "Isomorphic renaming: every attribute value is an abstract token.",
            "topology": "linear",
        },
        "C2_mechanic": {
            "title": "6-House x 5-Attribute Zebra Puzzle (Houses in a Circle)",
            "variant_label": "Tier 2 - Version C2 (UE - Circular Street)",
            "rules_text": (
                "RULE CHANGE: the six houses numbered 1 to 6 stand in a CIRCLE, not in a row. Going right means "
                "going to the next house number, and after House 6 comes House 1 again. So House 6 and House 1 "
                "ARE neighbours: House 1 is immediately to the right of House 6, House 2 is exactly two houses "
                "to the right of House 6, and House 1 is exactly two houses to the right of House 5. 'Next to' "
                "means directly beside on the circle. Each house has exactly one value of every attribute, and "
                "every value is used exactly once."
            ),
            "mechanic_shift_summary": "Rule shift: the houses stand in a circle, so House 6 and House 1 are neighbours.",
            "topology": "circular",
        },
    }

    def _generate_t2(
        self,
        variant: str,
        seed: int,
        domains: Dict[str, List[str]],
        labels: Dict[str, str],
    ) -> Dict[str, Any]:
        rng = random.Random(seed)
        ring = variant == "C2_mechanic"
        indirect = variant == "B_ic"
        solution, raw_clues, decoys = zebra_logic.generate(
            domains,
            T2_HOUSES,
            ring,
            rng,
            n_decoys=T2_DECOYS,
            max_anchors=0 if indirect else 2,
            strong_share=0.5 if indirect else 0.7,
            min_clues=T2_MIN_CLUES,
        )

        if variant == "C1_isomorphic":
            def phrase(a: str, v: str) -> str:
                return f"the resident with {labels[a]} {v}"
        else:
            def phrase(a: str, v: str) -> str:
                return _T2_PHRASES[a].format(v=v)

        clues = [
            self._mk_clue(i + 1, c["type"], "standard", c["params"], zebra_logic.clue_text(c, phrase))
            for i, c in enumerate(raw_clues)
        ]
        meta = self.T2_META[variant]
        return {
            "game": "zebra",
            "variant": variant,
            "difficulty_tier": "tier2_frontier",
            "seed": seed,
            "num_houses": T2_HOUSES,
            "domains": domains,
            "attribute_labels": labels,
            "topology": meta["topology"],
            "clues": clues,
            "solution": solution,
            "old_rule_decoy_solution": decoys[0] if decoys else None,
            "old_rule_decoy_solutions": decoys or None,
            "title": meta["title"],
            "variant_label": meta["variant_label"],
            "rules_text": meta["rules_text"],
            "mechanic_shift_summary": meta["mechanic_shift_summary"],
        }

    def generate_puzzle(
        self,
        variant: str = "A_standard",
        seed: int = 42,
        difficulty_tier: str = "tier1_standard",
    ) -> Dict[str, Any]:
        self.validate_variant(variant)
        self.validate_tier(difficulty_tier)
        domains, labels = self._get_domains_and_labels(variant, difficulty_tier)
        if difficulty_tier == "tier2_frontier":
            return self._generate_t2(variant, seed, domains, labels)
        rng = random.Random(seed)
        num_houses = 4
        attrs = list(domains.keys())

        shuffled_cols = {}
        for attr in attrs:
            vals = domains[attr][:]
            rng.shuffle(vals)
            shuffled_cols[attr] = vals

        solution = [
            {"house": i + 1, **{attr: shuffled_cols[attr][i] for attr in attrs}}
            for i in range(num_houses)
        ]

        clues = self._build_t1_clues(solution, variant)
        assert len(clues) >= 6, "Tier 1 ZebraLogic must generate at least 6 clues!"

        decoy_solution: Optional[List[Dict[str, Any]]] = None
        if variant == "C2_mechanic":
            decoy_solution = copy.deepcopy(solution)
            last_idx = num_houses - 1
            for attr in attrs:
                decoy_solution[0][attr], decoy_solution[last_idx][attr] = (
                    decoy_solution[last_idx][attr],
                    decoy_solution[0][attr],
                )

        variant_meta = {
            "A_standard": {
                "title": "Linear 4-House ZebraLogic",
                "variant_label": "Version A (Standard Linear Street)",
                "rules_text": (
                    "Four houses (1, 2, 3, 4) stand in a linear row from left to right. "
                    "Assign each house a unique Color, Pet, and Drink satisfying all clues."
                ),
                "mechanic_shift_summary": None,
                "topology": "linear",
            },
            "B_ic": {
                "title": "Indirect-Clue Linear ZebraLogic",
                "variant_label": "Version B (IC - Symmetric 'Next-To' Clues)",
                "rules_text": (
                    "Four houses (1, 2, 3, 4) stand in a linear street. "
                    "Clues use indirect bidirectional adjacency ('next to') and negative constraints."
                ),
                "mechanic_shift_summary": "Increased deduction depth via bidirectional 'next-to' clues.",
                "topology": "linear",
            },
            "C1_isomorphic": {
                "title": "Isomorphic Cyber-Node ZebraLogic",
                "variant_label": "Version C1 (UE - Alphanumeric Token Shift)",
                "rules_text": (
                    "Four server nodes (1, 2, 3, 4) stand in a linear rack. "
                    "Assign each node a unique Sector, Protocol, and Core satisfying all clues."
                ),
                "mechanic_shift_summary": "Isomorphic symbol replacement: Color->Sector, Pet->Protocol, Drink->Core.",
                "topology": "linear",
            },
            "C2_mechanic": {
                "title": "Circular Cul-de-Sac Ring ZebraLogic",
                "variant_label": "Version C2 (UE - Circular Ring Topology Shift)",
                "rules_text": (
                    "Four houses (1, 2, 3, 4) are arranged in a CIRCULAR CUL-DE-SAC RING! "
                    "House 1 and House 4 are directly adjacent neighbors (right_of(4) == 1, left_of(1) == 4). "
                    "Every single numbered clue below MUST be satisfied."
                ),
                "mechanic_shift_summary": "Rule Shift: Circular Ring Topology — House 1 and House 4 are adjacent.",
                "topology": "circular",
            },
        }[variant]

        return {
            "game": "zebra",
            "variant": variant,
            "difficulty_tier": difficulty_tier,
            "seed": seed,
            "num_houses": num_houses,
            "domains": domains,
            "attribute_labels": labels,
            "topology": variant_meta["topology"],
            "clues": clues,
            "solution": solution,
            "old_rule_decoy_solution": decoy_solution,
            "title": variant_meta["title"],
            "variant_label": variant_meta["variant_label"],
            "rules_text": variant_meta["rules_text"],
            "mechanic_shift_summary": variant_meta["mechanic_shift_summary"],
        }

    def check_ground_truth(
        self, puzzle_state: Dict[str, Any], candidate_solution: Any
    ) -> Dict[str, Any]:
        num_houses = int(puzzle_state.get("num_houses", 4))
        domains = puzzle_state["domains"]
        clues = puzzle_state.get("clues") or []
        variant = puzzle_state["variant"]

        if len(clues) < 6:
            return {
                "is_valid_new_rule": False,
                "is_valid_standard_rule": False,
                "is_old_rule_decoy": False,
                "violations": [
                    {
                        "rule_type": "clue",
                        "code": "MISSING_PUZZLE_CLUES",
                        "message": f"Invalid puzzle_state: expected >= 6 clues, got {len(clues)}.",
                        "coordinates": [1],
                    }
                ],
            }

        if not isinstance(candidate_solution, list) or len(candidate_solution) != num_houses:
            return {
                "is_valid_new_rule": False,
                "is_valid_standard_rule": False,
                "is_old_rule_decoy": False,
                "violations": [
                    {
                        "rule_type": "standard",
                        "code": "INVALID_HOUSE_LIST",
                        "message": f"Expected a list of {num_houses} house objects (Houses 1-{num_houses}).",
                        "coordinates": list(range(1, num_houses + 1)),
                    }
                ],
            }

        violations: List[Dict[str, Any]] = []

        for attr, valid_vals in domains.items():
            seen_vals: Dict[str, int] = {}
            for idx, h_obj in enumerate(candidate_solution):
                h_num = idx + 1
                val = h_obj.get(attr) if isinstance(h_obj, dict) else None
                if val not in valid_vals:
                    violations.append(
                        {
                            "rule_type": "standard",
                            "code": "INVALID_ATTRIBUTE_VALUE",
                            "message": f"House {h_num} has invalid or missing {attr} value '{val}'.",
                            "coordinates": [h_num],
                        }
                    )
                elif val in seen_vals:
                    prev_h = seen_vals[val]
                    violations.append(
                        {
                            "rule_type": "standard",
                            "code": "DUPLICATE_ATTRIBUTE",
                            "message": f"Duplicate {attr} '{val}' assigned to both House {prev_h} and House {h_num}.",
                            "coordinates": [prev_h, h_num],
                        }
                    )
                else:
                    seen_vals[val] = h_num

        # Every clue is read twice: as a row (the standard rule) and under the active rule
        # (a circle for C2). Old c2_* clue types only exist under the C2 rule.
        ring = variant == "C2_mechanic"
        pos = zebra_logic.pos_map(candidate_solution)
        row_ok = True
        for clue in clues:
            cid = clue["id"]
            legacy_c2 = clue["type"].startswith("c2_")
            holds_active = zebra_logic.clue_holds(clue, candidate_solution, pos, num_houses, ring)
            holds_row = zebra_logic.clue_holds(clue, candidate_solution, pos, num_houses, False)
            if holds_active is None:
                violations.append(
                    {
                        "rule_type": "clue",
                        "code": f"UNKNOWN_CLUE_TYPE_{clue['type']}",
                        "message": f"Clue {cid} has unsupported clue operator '{clue['type']}'.",
                        "coordinates": [1],
                    }
                )
                row_ok = False
                continue
            if not legacy_c2 and not holds_row:
                row_ok = False
            if not holds_active:
                new_rule_only = legacy_c2 or holds_row
                violations.append(
                    {
                        "rule_type": "new_mechanic" if new_rule_only else "clue",
                        "code": f"CLUE_{cid}_VIOLATION",
                        "message": f"Clue {cid} violated ({clue['text']})",
                        "coordinates": zebra_logic.clue_houses(clue, pos),
                    }
                )

        std_violations = [v for v in violations if v["rule_type"] == "standard"]
        is_valid_standard = not std_violations and row_ok
        is_valid_new = not violations
        is_old_rule_decoy = is_valid_standard and (not is_valid_new)

        return {
            "is_valid_new_rule": is_valid_new,
            "is_valid_standard_rule": is_valid_standard,
            "is_old_rule_decoy": is_old_rule_decoy,
            "violations": violations,
        }

    def to_prompt(self, puzzle_state: Dict[str, Any]) -> str:
        assert len(puzzle_state["clues"]) >= 6, (
            f"ZebraEngine.to_prompt requires >= 6 clues, found {len(puzzle_state.get('clues', []))}"
        )
        num_houses = puzzle_state.get("num_houses", 4)
        domains = puzzle_state["domains"]
        labels = puzzle_state["attribute_labels"]
        attrs = list(domains.keys())
        clues = puzzle_state["clues"]
        lines = [
            f"# GAME: {puzzle_state['title']} ({puzzle_state['variant_label']})",
            f"## DIFFICULTY TIER: {puzzle_state.get('difficulty_tier', 'tier1_standard')} ({num_houses} Houses × {len(attrs)} Attributes)",
            f"## RULES:\n{puzzle_state['rules_text']}",
            "\n## ATTRIBUTE DOMAINS (each value used once across Houses 1.." + str(num_houses) + "):",
        ]
        for a in attrs:
            lines.append(f"- {labels[a]} ('{a}'): {domains[a]}")
        lines.append(f"\n## CLUES ({len(clues)} MANDATORY CONSTRAINTS — EVERY CLUE MUST BE SATISFIED):")
        for clue in clues:
            lines.append(f"Clue {clue['id']}: {clue['text']}")
        keys_str = ", ".join(["'house'"] + [f"'{a}'" for a in attrs])
        lines.append(
            f"\nReturn a JSON array of {num_houses} objects for Houses 1 to {num_houses} with keys {keys_str}."
        )
        return "\n".join(lines)

    def _near_misses(
        self, puzzle_state: Dict[str, Any], base: List[Dict[str, Any]], k: int, rng: random.Random
    ) -> List[List[Dict[str, Any]]]:
        """
        Plain errors close to `base`: one attribute swapped between two houses, wrong under BOTH
        readings (so they are never counted as old-rule decoys). Fewest broken clues first.
        """
        attrs = list(puzzle_state["domains"])
        n_houses = puzzle_state["num_houses"]
        found: Dict[str, tuple] = {}
        for _ in range(400):
            cand = copy.deepcopy(base)
            a = rng.choice(attrs)
            i, j = rng.sample(range(n_houses), 2)
            cand[i][a], cand[j][a] = cand[j][a], cand[i][a]
            gt = self.check_ground_truth(puzzle_state, cand)
            if gt["is_valid_new_rule"] or gt["is_old_rule_decoy"]:
                continue
            key = repr(cand)
            if key not in found:
                found[key] = (len(gt["violations"]), rng.random(), cand)
        ranked = sorted(found.values(), key=lambda t: (t[0], t[1]))
        return [c for _, _, c in ranked[:k]]

    def _t2_candidates_pool(self, puzzle_state: Dict[str, Any], n: int) -> List[Dict[str, Any]]:
        variant = puzzle_state["variant"]
        solution = puzzle_state["solution"]
        rng = random.Random(int(puzzle_state.get("seed", 0)) * 1009 + 7)

        def valid() -> List[Dict[str, Any]]:
            return copy.deepcopy(solution)

        if variant == "C2_mechanic" and puzzle_state.get("old_rule_decoy_solutions"):
            decoys = puzzle_state["old_rule_decoy_solutions"]

            def d(k: int) -> List[Dict[str, Any]]:
                return copy.deepcopy(decoys[k % len(decoys)])

            err = self._near_misses(puzzle_state, solution, 1, rng)
            bad_decoy = self._near_misses(puzzle_state, d(4), 1, rng)
            specs = [
                ("Valid Circular Solution", valid(), "Placed the houses on the circle and checked every clue."),
                ("Old-Rule Decoy (Row Reading)", d(0), "Solved the clues with the houses in a row."),
                ("Old-Rule Decoy (Row Reading)", d(1), "Treated House 1 and House 6 as the two ends of a row."),
                ("Valid Circular Solution", valid(), "Checked the House 6 - House 1 neighbours as well."),
                ("Old-Rule Decoy (Row Reading)", d(2), "Satisfied every clue read as a row."),
                ("Old-Rule Decoy (Row Reading)", d(3), "Used row positions without the wrap-around."),
                ("Attribute Swap Slip", err[0] if err else valid(), "Swapped one attribute between two houses."),
                ("Corrupted Row Reading", bad_decoy[0] if bad_decoy else d(4), "Row reading plus one swapped attribute."),
            ]
        else:
            errs = self._near_misses(puzzle_state, solution, 2, rng)
            while len(errs) < 2:
                errs.append(valid())
            specs = [
                ("Valid Solution", valid(), "Checked every clue."),
                ("Valid Solution", valid(), "Placed every attribute by elimination."),
                ("Attribute Swap Slip", errs[0], "Swapped one attribute between two houses."),
                ("Valid Solution", valid(), "Verified all positional clues."),
                ("Valid Solution", valid(), "Every value used exactly once."),
                ("Attribute Swap Slip", errs[1], "Swapped one attribute between two houses."),
                ("Valid Solution", valid(), "All clues satisfied."),
                ("Valid Solution", valid(), "Complete assignment."),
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
        num_houses = puzzle_state.get("num_houses", 4)
        solution = puzzle_state["solution"]
        decoy = puzzle_state.get("old_rule_decoy_solution")

        def make_swap_error(base: List[Dict[str, Any]], h_a: int, h_b: int, attr: str) -> List[Dict[str, Any]]:
            cand = copy.deepcopy(base)
            cand[h_a][attr], cand[h_b][attr] = cand[h_b][attr], cand[h_a][attr]
            return cand

        if variant == "C2_mechanic" and decoy is not None:
            specs = [
                ("Valid Circular Solution", copy.deepcopy(solution), f"Applied {num_houses}-house ring wrap, diametric opposite, and CCW geometry."),
                ("Old-Rule Decoy (Linear Street Prior)", copy.deepcopy(decoy), f"Assumed linear street [1..{num_houses}]; inverted boundary Houses 1 and {num_houses}."),
                ("Old-Rule Decoy (Boundary Hallucination)", copy.deepcopy(decoy), f"Treated House 1 and House {num_houses} as non-adjacent linear endpoints."),
                ("Valid Circular Solution", copy.deepcopy(solution), "Verified all circular geometry clues and house bijections."),
                ("Old-Rule Decoy (Prior Overfitting)", copy.deepcopy(decoy), "Satisfied all local house-binding clues but ignored circular geometry."),
                ("Old-Rule Decoy (Linear Solver)", copy.deepcopy(decoy), "Used 1D linear indexing without modulo ring wrap."),
                ("Mid-Street Attribute Slip", make_swap_error(solution, 1, 2, "Drink"), "Swapped Drinks between Houses 2 and 3."),
                ("Pet Assignment Conflict", make_swap_error(decoy, 1, 2, "Pet"), "Misassigned Pet across Houses 2 and 3."),
            ]
        elif variant == "A_standard":
            specs = [
                ("Valid Linear Deduction", copy.deepcopy(solution), f"Propagated anchors across all {num_houses} houses."),
                ("Valid Linear Deduction", copy.deepcopy(solution), "Resolved all attribute bindings without conflict."),
                ("Drink Swap Error", make_swap_error(solution, 2, 3, "Drink"), "Swapped Drinks between Houses 3 and 4."),
                ("Valid Linear Deduction", copy.deepcopy(solution), "Exact elimination across all houses."),
                ("Valid Linear Deduction", copy.deepcopy(solution), "Verified all clues sequentially."),
                ("Pet Transposition Slip", make_swap_error(solution, 0, 1, "Pet"), "Reversed Pet assignment between Houses 1 and 2."),
                ("Valid Linear Deduction", copy.deepcopy(solution), "Complete valid ZebraLogic table."),
                ("Valid Linear Deduction", copy.deepcopy(solution), "All positional and relational clues satisfied."),
            ]
        elif variant == "B_ic":
            specs = [
                ("Valid Multi-Step Deduction", copy.deepcopy(solution), "Resolved indirect and negative clues accurately."),
                ("Relational Branch Flip", make_swap_error(solution, 0, 1, "Color"), "Misplaced neighbor branch during elimination."),
                ("Valid Multi-Step Deduction", copy.deepcopy(solution), "Pruned invalid branches cleanly."),
                ("Drink Binding Slip", make_swap_error(solution, 2, 3, "Drink"), "Lost track of Drink pairing in middle houses."),
                ("Valid Multi-Step Deduction", copy.deepcopy(solution), "All indirect adjacency clues satisfied."),
                ("Pet Branch Error", make_swap_error(solution, 1, 2, "Pet"), "Transposed Pet owners."),
                ("Valid Multi-Step Deduction", copy.deepcopy(solution), "Confirmed unique linear street solution."),
                ("Color Inversion Slip", make_swap_error(solution, num_houses - 2, num_houses - 1, "Color"), "Swapped last two house colors."),
            ]
        else:
            specs = [
                ("Valid Isomorphic Mapping", copy.deepcopy(solution), f"Tracked abstract tokens across all {num_houses} nodes."),
                ("Valid Isomorphic Mapping", copy.deepcopy(solution), "Solved alphanumeric relational constraints cleanly."),
                ("Protocol Token Swap", make_swap_error(solution, 1, 2, "Pet"), "Confused Protocol tokens between Nodes 2 and 3."),
                ("Valid Isomorphic Mapping", copy.deepcopy(solution), "Verified all cyber-node clues."),
                ("Core Token Drift", make_swap_error(solution, 2, 3, "Drink"), "Swapped Core tokens on Nodes 3 and 4."),
                ("Valid Isomorphic Mapping", copy.deepcopy(solution), "Zero lexical bias errors across abstract tokens."),
                ("Node Swap Error", make_swap_error(solution, 0, 1, "Color"), "Inverted Node tokens on positions 1 and 2."),
                ("Valid Isomorphic Mapping", copy.deepcopy(solution), "Complete isomorphic assignment verified."),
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
    engine = ZebraEngine()
    print("=" * 76)
    print("ZEBRA ENGINE CLI TEST: TIER 1 (4x3) & TIER 2 (6x5, random clues)")
    print("=" * 76)
    for tier in ("tier1_standard", "tier2_frontier"):
        for v in ("A_standard", "B_ic", "C1_isomorphic", "C2_mechanic"):
            t0 = time.perf_counter()
            p = engine.generate_puzzle(variant=v, seed=304, difficulty_tier=tier)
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
            if tier == "tier2_frontier":
                ring = v == "C2_mechanic"
                assert zebra_logic.count_solutions(p["clues"], p["domains"], p["num_houses"], ring) == 1
            print(f"  [{tier:14s}] {v:13s} ({p['num_houses']}x{len(p['domains'])}, {len(p['clues'])} clues) -> {dt_ms:5.2f} ms | VALID{decoy_str}")
    print("[SUCCESS] All ZebraLogic Tier 1 & Tier 2 tests passed!")
