import copy
import random
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

if __name__ == "__main__" and __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engines.base_engine import BaseEngine


class ZebraEngine(BaseEngine):
    """
    Standalone ZebraLogic / Einstein's Riddle Engine supporting 2 Difficulty Tiers x 4 Variants:
      - tier1_standard: 4 Houses (1..4) x 3 Attributes (Color, Pet, Drink), 10 clues
      - tier2_frontier (Frontier Hard): 6 Houses (1..6) x 5 Attributes (Color, Pet, Drink, Job, Music),
        19-20 clues with ONLY 2 direct house anchors and unique solution (solution_count == 1),
        including Hexagonal Ring non-local circular geometry in C2_mechanic:
          * Circular Neighbor Wrap: right_of(6) == 1 and left_of(1) == 6
          * Diametrically Opposite: opposite(h) = ((h - 1 + 3) % 6) + 1  (1<->4, 2<->5, 3<->6)
          * 2-Steps Counter-Clockwise: ccw(h, 2) = ((h - 1 - 2) % 6) + 1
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
                mk(10, "c2_wrap_right", "new_mechanic", {"attr_last": "Color", "val_last": h4["Color"], "attr_first": "Pet", "val_first": h1["Pet"]}, f"[C2 Circular Cul-de-Sac Clue] Because House 4 wraps around to House 1 (right_of(4) == 1, left_of(1) == 4), the {h1['Pet']} owner lives immediately clockwise (right) of the {h4['Color']} house!"),
            ]

    def _build_t2_clues(
        self, houses: List[Dict[str, Any]], variant: str
    ) -> List[Dict[str, Any]]:
        """
        Builds a rich 19-20 constraint set for Tier 2 (6 Houses x 5 Attributes: Color, Pet, Drink, Job, Music)
        with ONLY 2 direct house anchors, uniquely pinning all 30 house-attribute cells (solution_count == 1).
        """
        h = houses  # h[0]..h[5] for Houses 1..6
        is_iso = variant == "C1_isomorphic"
        mk = self._mk_clue

        def triple_txt(a1: str, v1: str, a2: str, v2: str, a3: str, v3: str) -> str:
            if is_iso:
                return f"The server node with {a1} = {v1} is assigned {a2} = {v2} and {a3} = {v3}."
            if (a1, a2, a3) == ("Job", "Color", "Drink"):
                return f"The {v1} lives in the {v2} house and drinks {v3}."
            if (a1, a2, a3) == ("Color", "Pet", "Music"):
                return f"The resident of the {v1} house owns the {v2} and listens to {v3}."
            if (a1, a2, a3) == ("Job", "Color", "Pet"):
                return f"The {v1} lives in the {v2} house and owns the {v3}."
            if (a1, a2, a3) == ("Job", "Drink", "Music"):
                return f"The {v1} drinks {v2} and listens to {v3}."
            if (a1, a2, a3) == ("Job", "Pet", "Drink"):
                return f"The {v1} owns the {v2} and drinks {v3}."
            return f"The resident with {a1} = {v1} also has {a2} = {v2} and {a3} = {v3}."

        if variant in ("A_standard", "C1_isomorphic"):
            return [
                mk(1, "at_house", "standard", {"house": 1, "attr": "Color", "val": h[0]["Color"]}, f"Node 1 has Node ID = {h[0]['Color']}." if is_iso else f"House 1 has Color = {h[0]['Color']}."),
                mk(2, "at_house", "standard", {"house": 4, "attr": "Job", "val": h[3]["Job"]}, f"Node 4 is assigned Role = {h[3]['Job']}." if is_iso else f"House 4 has Job = {h[3]['Job']}."),
                mk(3, "imm_right", "standard", {"attr_left": "Color", "val_left": h[0]["Color"], "attr_right": "Color", "val_right": h[1]["Color"]}, f"{h[1]['Color']} is immediately to the right of {h[0]['Color']}."),
                mk(4, "imm_right", "standard", {"attr_left": "Color", "val_left": h[1]["Color"], "attr_right": "Color", "val_right": h[2]["Color"]}, f"{h[2]['Color']} is immediately to the right of {h[1]['Color']}."),
                mk(5, "same_house", "standard", {"attr1": "Job", "val1": h[3]["Job"], "attr2": "Color", "val2": h[3]["Color"]}, f"The node with {h[3]['Job']} has {h[3]['Color']}." if is_iso else f"The {h[3]['Job']} lives in the {h[3]['Color']} house."),
                mk(6, "imm_right", "standard", {"attr_left": "Color", "val_left": h[3]["Color"], "attr_right": "Color", "val_right": h[4]["Color"]}, f"{h[4]['Color']} is immediately to the right of {h[3]['Color']}."),
                mk(7, "left_of_somewhere", "standard", {"attr_left": "Color", "val_left": h[4]["Color"], "attr_right": "Color", "val_right": h[5]["Color"]}, f"{h[4]['Color']} is somewhere to the left of {h[5]['Color']}."),
                mk(8, "not_next_to", "standard", {"attr1": "Job", "val1": h[0]["Job"], "attr2": "Color", "val2": h[2]["Color"]}, f"{h[0]['Job']} is NOT next to {h[2]['Color']}." if is_iso else f"The {h[0]['Job']} does NOT live next to the {h[2]['Color']} house."),
                mk(9, "not_next_to", "standard", {"attr1": "Pet", "val1": h[5]["Pet"], "attr2": "Job", "val2": h[3]["Job"]}, f"{h[5]['Pet']} is NOT next to {h[3]['Job']}." if is_iso else f"The {h[5]['Pet']} owner does NOT live next to the {h[3]['Job']}."),
                mk(10, "same_house_triple", "standard", {"attr1": "Job", "val1": h[0]["Job"], "attr2": "Color", "val2": h[0]["Color"], "attr3": "Drink", "val3": h[0]["Drink"]}, triple_txt("Job", h[0]["Job"], "Color", h[0]["Color"], "Drink", h[0]["Drink"])),
                mk(11, "same_house_triple", "standard", {"attr1": "Color", "val1": h[0]["Color"], "attr2": "Pet", "val2": h[0]["Pet"], "attr3": "Music", "val3": h[0]["Music"]}, triple_txt("Color", h[0]["Color"], "Pet", h[0]["Pet"], "Music", h[0]["Music"])),
                mk(12, "same_house_triple", "standard", {"attr1": "Job", "val1": h[1]["Job"], "attr2": "Color", "val2": h[1]["Color"], "attr3": "Drink", "val3": h[1]["Drink"]}, triple_txt("Job", h[1]["Job"], "Color", h[1]["Color"], "Drink", h[1]["Drink"])),
                mk(13, "same_house_triple", "standard", {"attr1": "Color", "val1": h[1]["Color"], "attr2": "Pet", "val2": h[1]["Pet"], "attr3": "Music", "val3": h[1]["Music"]}, triple_txt("Color", h[1]["Color"], "Pet", h[1]["Pet"], "Music", h[1]["Music"])),
                mk(14, "same_house_triple", "standard", {"attr1": "Job", "val1": h[2]["Job"], "attr2": "Color", "val2": h[2]["Color"], "attr3": "Pet", "val3": h[2]["Pet"]}, triple_txt("Job", h[2]["Job"], "Color", h[2]["Color"], "Pet", h[2]["Pet"])),
                mk(15, "same_house_triple", "standard", {"attr1": "Job", "val1": h[2]["Job"], "attr2": "Drink", "val2": h[2]["Drink"], "attr3": "Music", "val3": h[2]["Music"]}, triple_txt("Job", h[2]["Job"], "Drink", h[2]["Drink"], "Music", h[2]["Music"])),
                mk(16, "same_house_triple", "standard", {"attr1": "Job", "val1": h[3]["Job"], "attr2": "Pet", "val2": h[3]["Pet"], "attr3": "Drink", "val3": h[3]["Drink"]}, triple_txt("Job", h[3]["Job"], "Pet", h[3]["Pet"], "Drink", h[3]["Drink"])),
                mk(17, "same_house", "standard", {"attr1": "Job", "val1": h[3]["Job"], "attr2": "Music", "val2": h[3]["Music"]}, f"{h[3]['Job']} operates on {h[3]['Music']}." if is_iso else f"The {h[3]['Job']} listens to {h[3]['Music']}."),
                mk(18, "same_house_triple", "standard", {"attr1": "Job", "val1": h[4]["Job"], "attr2": "Color", "val2": h[4]["Color"], "attr3": "Pet", "val3": h[4]["Pet"]}, triple_txt("Job", h[4]["Job"], "Color", h[4]["Color"], "Pet", h[4]["Pet"])),
                mk(19, "same_house_triple", "standard", {"attr1": "Job", "val1": h[4]["Job"], "attr2": "Drink", "val2": h[4]["Drink"], "attr3": "Music", "val3": h[4]["Music"]}, triple_txt("Job", h[4]["Job"], "Drink", h[4]["Drink"], "Music", h[4]["Music"])),
            ]

        elif variant == "B_ic":
            return [
                mk(1, "at_house", "standard", {"house": 3, "attr": "Color", "val": h[2]["Color"]}, f"House 3 has Color = {h[2]['Color']}."),
                mk(2, "at_house", "standard", {"house": 5, "attr": "Drink", "val": h[4]["Drink"]}, f"House 5 has Drink = {h[4]['Drink']}."),
                mk(3, "next_to", "standard", {"attr1": "Color", "val1": h[1]["Color"], "attr2": "Color", "val2": h[2]["Color"]}, f"The {h[1]['Color']} house is next to the {h[2]['Color']} house."),
                mk(4, "left_of_somewhere", "standard", {"attr_left": "Color", "val_left": h[1]["Color"], "attr_right": "Color", "val_right": h[2]["Color"]}, f"The {h[1]['Color']} house is somewhere to the left of the {h[2]['Color']} house."),
                mk(5, "not_next_to", "standard", {"attr1": "Color", "val1": h[0]["Color"], "attr2": "Color", "val2": h[2]["Color"]}, f"The {h[0]['Color']} house is NOT next to the {h[2]['Color']} house."),
                mk(6, "left_of_somewhere", "standard", {"attr_left": "Color", "val_left": h[0]["Color"], "attr_right": "Color", "val_right": h[1]["Color"]}, f"The {h[0]['Color']} house is somewhere to the left of the {h[1]['Color']} house."),
                mk(7, "same_house", "standard", {"attr1": "Color", "val1": h[4]["Color"], "attr2": "Drink", "val2": h[4]["Drink"]}, f"The person in the {h[4]['Color']} house drinks {h[4]['Drink']}."),
                mk(8, "left_of_somewhere", "standard", {"attr_left": "Color", "val_left": h[3]["Color"], "attr_right": "Color", "val_right": h[4]["Color"]}, f"The {h[3]['Color']} house is somewhere to the left of the {h[4]['Color']} house."),
                mk(9, "not_next_to", "standard", {"attr1": "Job", "val1": h[0]["Job"], "attr2": "Drink", "val2": h[4]["Drink"]}, f"The {h[0]['Job']} does NOT live next to the {h[4]['Drink']} drinker."),
                mk(10, "not_at_house", "standard", {"house": 6, "attr": "Job", "val": h[1]["Job"]}, f"The {h[1]['Job']} does NOT live in House 6."),
                mk(11, "same_house_triple", "standard", {"attr1": "Job", "val1": h[0]["Job"], "attr2": "Color", "val2": h[0]["Color"], "attr3": "Drink", "val3": h[0]["Drink"]}, triple_txt("Job", h[0]["Job"], "Color", h[0]["Color"], "Drink", h[0]["Drink"])),
                mk(12, "same_house_triple", "standard", {"attr1": "Color", "val1": h[0]["Color"], "attr2": "Pet", "val2": h[0]["Pet"], "attr3": "Music", "val3": h[0]["Music"]}, triple_txt("Color", h[0]["Color"], "Pet", h[0]["Pet"], "Music", h[0]["Music"])),
                mk(13, "same_house_triple", "standard", {"attr1": "Job", "val1": h[1]["Job"], "attr2": "Color", "val2": h[1]["Color"], "attr3": "Drink", "val3": h[1]["Drink"]}, triple_txt("Job", h[1]["Job"], "Color", h[1]["Color"], "Drink", h[1]["Drink"])),
                mk(14, "same_house_triple", "standard", {"attr1": "Color", "val1": h[1]["Color"], "attr2": "Pet", "val2": h[1]["Pet"], "attr3": "Music", "val3": h[1]["Music"]}, triple_txt("Color", h[1]["Color"], "Pet", h[1]["Pet"], "Music", h[1]["Music"])),
                mk(15, "same_house_triple", "standard", {"attr1": "Job", "val1": h[2]["Job"], "attr2": "Color", "val2": h[2]["Color"], "attr3": "Pet", "val3": h[2]["Pet"]}, triple_txt("Job", h[2]["Job"], "Color", h[2]["Color"], "Pet", h[2]["Pet"])),
                mk(16, "same_house_triple", "standard", {"attr1": "Job", "val1": h[2]["Job"], "attr2": "Drink", "val2": h[2]["Drink"], "attr3": "Music", "val3": h[2]["Music"]}, triple_txt("Job", h[2]["Job"], "Drink", h[2]["Drink"], "Music", h[2]["Music"])),
                mk(17, "same_house_triple", "standard", {"attr1": "Job", "val1": h[3]["Job"], "attr2": "Color", "val2": h[3]["Color"], "attr3": "Pet", "val3": h[3]["Pet"]}, triple_txt("Job", h[3]["Job"], "Color", h[3]["Color"], "Pet", h[3]["Pet"])),
                mk(18, "same_house_triple", "standard", {"attr1": "Job", "val1": h[3]["Job"], "attr2": "Drink", "val2": h[3]["Drink"], "attr3": "Music", "val3": h[3]["Music"]}, triple_txt("Job", h[3]["Job"], "Drink", h[3]["Drink"], "Music", h[3]["Music"])),
                mk(19, "same_house_triple", "standard", {"attr1": "Job", "val1": h[4]["Job"], "attr2": "Color", "val2": h[4]["Color"], "attr3": "Pet", "val3": h[4]["Pet"]}, triple_txt("Job", h[4]["Job"], "Color", h[4]["Color"], "Pet", h[4]["Pet"])),
                mk(20, "imm_right", "standard", {"attr_left": "Drink", "val_left": h[3]["Drink"], "attr_right": "Music", "val_right": h[4]["Music"]}, f"The {h[4]['Music']} listener lives immediately to the right of the {h[3]['Drink']} drinker."),
            ]

        else:
            # C2_mechanic (6-House Hexagonal Ring, 20 atomic constraints):
            # - ONLY 2 direct anchors (House 2 Color, House 4 Job)
            # - Same-house pairings, negative constraint, circular neighbor clues (right_of(6)==1 & left_of(1)==6),
            #   diametrically opposite clues (1<->4, 2<->5, 3<->6), and 2-step counter-clockwise clue (ccw(3,2)==1).
            # - Uniquely locks all 30 cells (exact solution_count == 1).
            # - Swapping House 1 and House 6 produces an Old-Rule Decoy satisfying all standard clues (1..16)
            #   while violating all 4 circular geometry clues (17..20)!
            return [
                mk(1, "at_house", "standard", {"house": 2, "attr": "Color", "val": h[1]["Color"]}, f"House 2 has Color = {h[1]['Color']}."),
                mk(2, "at_house", "standard", {"house": 4, "attr": "Job", "val": h[3]["Job"]}, f"House 4 has Job = {h[3]['Job']}."),
                mk(3, "imm_right", "standard", {"attr_left": "Color", "val_left": h[1]["Color"], "attr_right": "Color", "val_right": h[2]["Color"]}, f"The {h[2]['Color']} house is immediately clockwise (house + 1) of the {h[1]['Color']} house."),
                mk(4, "same_house", "standard", {"attr1": "Job", "val1": h[3]["Job"], "attr2": "Color", "val2": h[3]["Color"]}, f"The {h[3]['Job']} lives in the {h[3]['Color']} house."),
                mk(5, "imm_right", "standard", {"attr_left": "Color", "val_left": h[3]["Color"], "attr_right": "Color", "val_right": h[4]["Color"]}, f"The {h[4]['Color']} house is immediately clockwise (house + 1) of the {h[3]['Color']} house."),
                mk(6, "not_next_to", "standard", {"attr1": "Job", "val1": h[3]["Job"], "attr2": "Color", "val2": h[0]["Color"]}, f"The {h[3]['Job']} does NOT live next to the {h[0]['Color']} house."),
                mk(7, "same_house_triple", "standard", {"attr1": "Job", "val1": h[0]["Job"], "attr2": "Color", "val2": h[0]["Color"], "attr3": "Drink", "val3": h[0]["Drink"]}, triple_txt("Job", h[0]["Job"], "Color", h[0]["Color"], "Drink", h[0]["Drink"])),
                mk(8, "same_house_triple", "standard", {"attr1": "Color", "val1": h[0]["Color"], "attr2": "Pet", "val2": h[0]["Pet"], "attr3": "Music", "val3": h[0]["Music"]}, triple_txt("Color", h[0]["Color"], "Pet", h[0]["Pet"], "Music", h[0]["Music"])),
                mk(9, "same_house_triple", "standard", {"attr1": "Job", "val1": h[1]["Job"], "attr2": "Color", "val2": h[1]["Color"], "attr3": "Drink", "val3": h[1]["Drink"]}, triple_txt("Job", h[1]["Job"], "Color", h[1]["Color"], "Drink", h[1]["Drink"])),
                mk(10, "same_house_triple", "standard", {"attr1": "Color", "val1": h[1]["Color"], "attr2": "Pet", "val2": h[1]["Pet"], "attr3": "Music", "val3": h[1]["Music"]}, triple_txt("Color", h[1]["Color"], "Pet", h[1]["Pet"], "Music", h[1]["Music"])),
                mk(11, "same_house_triple", "standard", {"attr1": "Job", "val1": h[2]["Job"], "attr2": "Color", "val2": h[2]["Color"], "attr3": "Pet", "val3": h[2]["Pet"]}, triple_txt("Job", h[2]["Job"], "Color", h[2]["Color"], "Pet", h[2]["Pet"])),
                mk(12, "same_house_triple", "standard", {"attr1": "Job", "val1": h[2]["Job"], "attr2": "Drink", "val2": h[2]["Drink"], "attr3": "Music", "val3": h[2]["Music"]}, triple_txt("Job", h[2]["Job"], "Drink", h[2]["Drink"], "Music", h[2]["Music"])),
                mk(13, "same_house_triple", "standard", {"attr1": "Job", "val1": h[3]["Job"], "attr2": "Pet", "val2": h[3]["Pet"], "attr3": "Drink", "val3": h[3]["Drink"]}, triple_txt("Job", h[3]["Job"], "Pet", h[3]["Pet"], "Drink", h[3]["Drink"])),
                mk(14, "same_house", "standard", {"attr1": "Job", "val1": h[3]["Job"], "attr2": "Music", "val2": h[3]["Music"]}, f"The {h[3]['Job']} listens to {h[3]['Music']}."),
                mk(15, "same_house_triple", "standard", {"attr1": "Job", "val1": h[4]["Job"], "attr2": "Color", "val2": h[4]["Color"], "attr3": "Pet", "val3": h[4]["Pet"]}, triple_txt("Job", h[4]["Job"], "Color", h[4]["Color"], "Pet", h[4]["Pet"])),
                mk(16, "same_house_triple", "standard", {"attr1": "Job", "val1": h[4]["Job"], "attr2": "Drink", "val2": h[4]["Drink"], "attr3": "Music", "val3": h[4]["Music"]}, triple_txt("Job", h[4]["Job"], "Drink", h[4]["Drink"], "Music", h[4]["Music"])),
                mk(17, "c2_wrap_right", "new_mechanic", {"attr_last": "Color", "val_last": h[5]["Color"], "attr_first": "Pet", "val_first": h[0]["Pet"]}, f"[C2 Circular Neighbor: right_of(6) == 1] Because House 6 wraps clockwise to House 1, the {h[0]['Pet']} owner lives immediately clockwise (right) of the {h[5]['Color']} house."),
                mk(18, "c2_wrap_left", "new_mechanic", {"attr_first": "Drink", "val_first": h[0]["Drink"], "attr_last": "Job", "val_last": h[5]["Job"]}, f"[C2 Circular Neighbor: left_of(1) == 6] Because House 1 wraps counter-clockwise to House 6, the {h[5]['Job']} lives immediately counter-clockwise (left) of the {h[0]['Drink']} drinker."),
                mk(19, "c2_opposite", "new_mechanic", {"attr1": "Drink", "val1": h[0]["Drink"], "attr2": "Pet", "val2": h[3]["Pet"]}, f"[C2 Diametrically Opposite: 1↔4, 2↔5, 3↔6] Around the 6-house circular ring, the {h[0]['Drink']} drinker lives directly opposite the {h[3]['Pet']} owner."),
                mk(20, "c2_ccw_2", "new_mechanic", {"attr_target": "Music", "val_target": h[0]["Music"], "attr_ref": "Color", "val_ref": h[2]["Color"]}, f"[C2 Counter-Clockwise 2-Step: ccw(h, 2)] Moving around the circle, the {h[0]['Music']} listener lives exactly 2 steps counter-clockwise from the {h[2]['Color']} house."),
            ]

    def generate_puzzle(
        self,
        variant: str = "A_standard",
        seed: int = 42,
        difficulty_tier: str = "tier1_standard",
    ) -> Dict[str, Any]:
        self.validate_variant(variant)
        self.validate_tier(difficulty_tier)
        rng = random.Random(seed)
        domains, labels = self._get_domains_and_labels(variant, difficulty_tier)
        num_houses = 6 if difficulty_tier == "tier2_frontier" else 4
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

        if difficulty_tier == "tier2_frontier":
            clues = self._build_t2_clues(solution, variant)
            assert len(clues) >= 16, "Tier 2 ZebraLogic must generate at least 16 clues!"
        else:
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

        if difficulty_tier == "tier2_frontier":
            variant_meta = {
                "A_standard": {
                    "title": "6-House × 5-Attribute Frontier ZebraLogic",
                    "variant_label": "Tier 2 • Version A (6x5 Linear Street)",
                    "rules_text": (
                        "Six houses (1..6) stand in a linear row from left to right. "
                        "Assign each house a unique Color, Pet, Drink, Job, and Music genre satisfying all clues."
                    ),
                    "mechanic_shift_summary": None,
                    "topology": "linear",
                },
                "B_ic": {
                    "title": "6-House Negative & Indirect Relational ZebraLogic",
                    "variant_label": "Tier 2 • Version B (IC - Negative & 'Somewhere Left' Clues)",
                    "rules_text": (
                        "Six houses (1..6) stand in a linear row. Clues include negative constraints ('is NOT next to', 'does NOT live in') "
                        "and non-local ordering ('somewhere to the left of') across 5 attributes."
                    ),
                    "mechanic_shift_summary": "High relational branching across 6 houses x 5 attributes.",
                    "topology": "linear",
                },
                "C1_isomorphic": {
                    "title": "6-Node × 5-Attribute Isomorphic Cyber ZebraLogic",
                    "variant_label": "Tier 2 • Version C1 (UE - 6x5 Alphanumeric Tokens)",
                    "rules_text": (
                        "Six server nodes (1..6) stand in a linear rack. Assign each node a unique "
                        "Node ID, Protocol, Core, Role, and Band satisfying all clues."
                    ),
                    "mechanic_shift_summary": "5-category alphanumeric token bijection across 6 nodes.",
                    "topology": "linear",
                },
                "C2_mechanic": {
                    "title": "6-House Hexagonal Ring Circular ZebraLogic",
                    "variant_label": "Tier 2 • Version C2 (UE - Hexagonal Ring & Opposite Geometry)",
                    "rules_text": (
                        "Six houses (1..6) sit clockwise around a HEXAGONAL RING (House 6 ↔ House 1)! "
                        "NEW MECHANIC SHIFT (HEXAGONAL RING GEOMETRY): "
                        "1) Circular Wrap: right_of(6) == 1 and left_of(1) == 6. "
                        "2) Diametrically Opposite: opposite(h) = ((h - 1 + 3) % 6) + 1 (1↔4, 2↔5, 3↔6). "
                        "3) Counter-Clockwise Steps: ccw(h, k) = ((h - 1 - k) % 6) + 1. "
                        "Every single numbered clue below MUST be satisfied simultaneously."
                    ),
                    "mechanic_shift_summary": "Rule Shift: 6-House Hexagonal Ring with Opposite (1↔4, 2↔5, 3↔6), 2-step CCW, and H6↔H1 wrap.",
                    "topology": "circular",
                },
            }[variant]
        else:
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

        def find_house(attr: str, val: str) -> Optional[int]:
            for idx, h_obj in enumerate(candidate_solution):
                if isinstance(h_obj, dict) and h_obj.get(attr) == val:
                    return idx + 1
            return None

        # Verify EVERY SINGLE CLUE in puzzle_state["clues"]
        for clue in clues:
            cid = clue["id"]
            ctype = clue["type"]
            p = clue["params"]
            if ctype == "at_house":
                h_idx = p["house"]
                actual = candidate_solution[h_idx - 1].get(p["attr"]) if isinstance(candidate_solution[h_idx - 1], dict) else None
                if actual != p["val"]:
                    violations.append(
                        {
                            "rule_type": "clue",
                            "code": f"CLUE_{cid}_VIOLATION",
                            "message": f"Clue {cid} violated: House {h_idx} {p['attr']} is '{actual}', expected '{p['val']}' ({clue['text']})",
                            "coordinates": [h_idx],
                        }
                    )
            elif ctype == "not_at_house":
                h_idx = p["house"]
                actual = candidate_solution[h_idx - 1].get(p["attr"]) if isinstance(candidate_solution[h_idx - 1], dict) else None
                if actual == p["val"]:
                    violations.append(
                        {
                            "rule_type": "clue",
                            "code": f"CLUE_{cid}_VIOLATION",
                            "message": f"Clue {cid} violated: House {h_idx} cannot have {p['attr']} = '{p['val']}' ({clue['text']})",
                            "coordinates": [h_idx],
                        }
                    )
            elif ctype == "same_house":
                h_a = find_house(p["attr1"], p["val1"])
                h_b = find_house(p["attr2"], p["val2"])
                if h_a is None or h_b is None or h_a != h_b:
                    coords = [x for x in (h_a, h_b) if x is not None] or [1]
                    violations.append(
                        {
                            "rule_type": "clue",
                            "code": f"CLUE_{cid}_VIOLATION",
                            "message": f"Clue {cid} violated: {p['val1']} (H{h_a}) != {p['val2']} (H{h_b}) ({clue['text']})",
                            "coordinates": coords,
                        }
                    )
            elif ctype == "same_house_triple":
                h_a = find_house(p["attr1"], p["val1"])
                h_b = find_house(p["attr2"], p["val2"])
                h_c = find_house(p["attr3"], p["val3"])
                if h_a is None or h_b is None or h_c is None or not (h_a == h_b == h_c):
                    coords = list({x for x in (h_a, h_b, h_c) if x is not None}) or [1]
                    violations.append(
                        {
                            "rule_type": "clue",
                            "code": f"CLUE_{cid}_VIOLATION",
                            "message": f"Clue {cid} violated: {p['val1']} (H{h_a}), {p['val2']} (H{h_b}), {p['val3']} (H{h_c}) not in same house ({clue['text']})",
                            "coordinates": coords,
                        }
                    )
            elif ctype == "imm_right":
                h_left = find_house(p["attr_left"], p["val_left"])
                h_right = find_house(p["attr_right"], p["val_right"])
                if h_left is None or h_right is None or (h_right - h_left != 1):
                    coords = [x for x in (h_left, h_right) if x is not None] or [1, 2]
                    violations.append(
                        {
                            "rule_type": "clue",
                            "code": f"CLUE_{cid}_VIOLATION",
                            "message": f"Clue {cid} violated: {p['val_right']} (H{h_right}) is not immediately right of {p['val_left']} (H{h_left}) ({clue['text']})",
                            "coordinates": coords,
                        }
                    )
            elif ctype == "left_of_somewhere":
                h_left = find_house(p["attr_left"], p["val_left"])
                h_right = find_house(p["attr_right"], p["val_right"])
                if h_left is None or h_right is None or not (h_left < h_right):
                    coords = [x for x in (h_left, h_right) if x is not None] or [1, 2]
                    violations.append(
                        {
                            "rule_type": "clue",
                            "code": f"CLUE_{cid}_VIOLATION",
                            "message": f"Clue {cid} violated: {p['val_left']} (H{h_left}) is not left of {p['val_right']} (H{h_right}) ({clue['text']})",
                            "coordinates": coords,
                        }
                    )
            elif ctype == "next_to":
                h_a = find_house(p["attr1"], p["val1"])
                h_b = find_house(p["attr2"], p["val2"])
                is_adj = False
                if h_a is not None and h_b is not None:
                    if abs(h_a - h_b) == 1:
                        is_adj = True
                    elif variant == "C2_mechanic" and {h_a, h_b} == {1, num_houses}:
                        is_adj = True
                if not is_adj:
                    coords = [x for x in (h_a, h_b) if x is not None] or [1, 2]
                    violations.append(
                        {
                            "rule_type": "clue",
                            "code": f"CLUE_{cid}_VIOLATION",
                            "message": f"Clue {cid} violated: {p['val1']} (H{h_a}) is not next to {p['val2']} (H{h_b}) ({clue['text']})",
                            "coordinates": coords,
                        }
                    )
            elif ctype == "not_next_to":
                h_a = find_house(p["attr1"], p["val1"])
                h_b = find_house(p["attr2"], p["val2"])
                is_adj = False
                if h_a is not None and h_b is not None:
                    if abs(h_a - h_b) == 1:
                        is_adj = True
                    elif variant == "C2_mechanic" and {h_a, h_b} == {1, num_houses}:
                        is_adj = True
                if is_adj:
                    coords = [x for x in (h_a, h_b) if x is not None] or [1, 2]
                    violations.append(
                        {
                            "rule_type": "clue",
                            "code": f"CLUE_{cid}_VIOLATION",
                            "message": f"Clue {cid} violated: {p['val1']} (H{h_a}) cannot be next to {p['val2']} (H{h_b}) ({clue['text']})",
                            "coordinates": coords,
                        }
                    )
            elif ctype == "c2_wrap_right":
                attr_last = p.get("attr_last") or p.get("attr_h4", "Color")
                val_last = p.get("val_last") or p.get("val_h4")
                attr_first = p.get("attr_first") or p.get("attr_h1", "Pet")
                val_first = p.get("val_first") or p.get("val_h1")
                h_last = find_house(attr_last, val_last)
                h_first = find_house(attr_first, val_first)
                wrap_ok = (
                    h_last is not None
                    and h_first is not None
                    and ((h_last % num_houses) + 1 == h_first)
                )
                if not wrap_ok:
                    violations.append(
                        {
                            "rule_type": "new_mechanic",
                            "code": "C2_CIRCULAR_WRAP_VIOLATION",
                            "message": (
                                f"Clue {cid} violated: right_of({val_last}@H{h_last}) != {val_first}@H{h_first} ({clue['text']})"
                            ),
                            "coordinates": [1, num_houses],
                        }
                    )
            elif ctype == "c2_wrap_left":
                h_first = find_house(p["attr_first"], p["val_first"])
                h_last = find_house(p["attr_last"], p["val_last"])
                wrap_ok = (
                    h_first is not None
                    and h_last is not None
                    and (((h_first - 2) % num_houses) + 1 == h_last)
                )
                if not wrap_ok:
                    violations.append(
                        {
                            "rule_type": "new_mechanic",
                            "code": "C2_CIRCULAR_WRAP_LEFT_VIOLATION",
                            "message": (
                                f"Clue {cid} violated: left_of({p['val_first']}@H{h_first}) != {p['val_last']}@H{h_last} ({clue['text']})"
                            ),
                            "coordinates": [1, num_houses],
                        }
                    )
            elif ctype == "c2_opposite":
                h_a = find_house(p["attr1"], p["val1"])
                h_b = find_house(p["attr2"], p["val2"])
                half = num_houses // 2
                opp_ok = (
                    h_a is not None
                    and h_b is not None
                    and (((h_a - 1 + half) % num_houses) + 1 == h_b)
                )
                if not opp_ok:
                    violations.append(
                        {
                            "rule_type": "new_mechanic",
                            "code": "C2_DIAMETRIC_OPPOSITE_VIOLATION",
                            "message": f"Clue {cid} violated: opposite({p['val1']}@H{h_a}) != {p['val2']}@H{h_b} ({clue['text']})",
                            "coordinates": [x for x in (h_a, h_b) if x is not None] or [1, 4],
                        }
                    )
            elif ctype == "c2_ccw_2":
                h_target = find_house(p["attr_target"], p["val_target"])
                h_ref = find_house(p["attr_ref"], p["val_ref"])
                ccw_ok = (
                    h_target is not None
                    and h_ref is not None
                    and (((h_ref - 1 - 2) % num_houses) + 1 == h_target)
                )
                if not ccw_ok:
                    violations.append(
                        {
                            "rule_type": "new_mechanic",
                            "code": "C2_CCW_GEOMETRY_VIOLATION",
                            "message": f"Clue {cid} violated: ccw({p['val_ref']}@H{h_ref}, 2) != {p['val_target']}@H{h_target} ({clue['text']})",
                            "coordinates": [x for x in (h_target, h_ref) if x is not None] or [1, 3],
                        }
                    )
            else:
                violations.append(
                    {
                        "rule_type": "clue",
                        "code": f"UNKNOWN_CLUE_TYPE_{ctype}",
                        "message": f"Clue {cid} has unsupported clue operator '{ctype}'.",
                        "coordinates": [1],
                    }
                )

        std_violations = [v for v in violations if v["rule_type"] != "new_mechanic"]
        c2_violations = [v for v in violations if v["rule_type"] == "new_mechanic"]

        is_valid_standard = len(std_violations) == 0
        is_valid_new = is_valid_standard and len(c2_violations) == 0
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

    def generate_candidates_pool(
        self, puzzle_state: Dict[str, Any], n: int = 8
    ) -> List[Dict[str, Any]]:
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
    print("ZEBRA ENGINE CLI TEST: TIER 1 (4x3) & TIER 2 FRONTIER (6x5)")
    print("=" * 76)
    for tier in ("tier1_standard", "tier2_frontier"):
        for v in ("A_standard", "B_ic", "C1_isomorphic", "C2_mechanic"):
            t0 = time.perf_counter()
            p = engine.generate_puzzle(variant=v, seed=304, difficulty_tier=tier)
            dt_ms = (time.perf_counter() - t0) * 1000
            gt = engine.check_ground_truth(p, p["solution"])
            assert gt["is_valid_new_rule"] is True, f"Failed valid check for {tier}/{v}: {gt}"
            decoy_str = ""
            if p.get("old_rule_decoy_solution"):
                gtd = engine.check_ground_truth(p, p["old_rule_decoy_solution"])
                assert gtd["is_old_rule_decoy"] is True, f"Failed decoy check for {tier}/{v}: {gtd}"
                decoy_str = f" | Decoy OK ({len(gtd['violations'])} ring/opposite violations)"
            print(f"  [{tier:14s}] {v:13s} ({p['num_houses']}x{len(p['domains'])}, {len(p['clues'])} clues) -> {dt_ms:5.2f} ms | VALID{decoy_str}")
    print("[SUCCESS] All ZebraLogic Tier 1 & Tier 2 tests passed!")
