from abc import ABC, abstractmethod
from typing import Any, Dict, List


class BaseEngine(ABC):
    """
    Abstract base class for all OOD-Verify Arena standalone game engines.
    Supports:
      - 4 variants: A_standard, B_ic, C1_isomorphic, C2_mechanic
      - 2 difficulty tiers:
          * tier1_standard (4x4 Sudoku / 6x6 Battleship / 4x3 ZebraLogic)
          * tier2_frontier (9x9 Anti-Knight Sudoku / 8x8 Toroidal Battleship / 6x5 Hexagonal ZebraLogic)
    """

    VALID_VARIANTS = ("A_standard", "B_ic", "C1_isomorphic", "C2_mechanic")
    VALID_TIERS = ("tier1_standard", "tier2_frontier")

    def validate_variant(self, variant: str) -> str:
        if variant not in self.VALID_VARIANTS:
            raise ValueError(
                f"Invalid variant '{variant}'. Must be one of {self.VALID_VARIANTS}"
            )
        return variant

    def validate_tier(self, difficulty_tier: str) -> str:
        if difficulty_tier not in self.VALID_TIERS:
            raise ValueError(
                f"Invalid difficulty_tier '{difficulty_tier}'. Must be one of {self.VALID_TIERS}"
            )
        return difficulty_tier

    @abstractmethod
    def generate_puzzle(
        self,
        variant: str = "A_standard",
        seed: int = 42,
        difficulty_tier: str = "tier1_standard",
    ) -> Dict[str, Any]:
        pass

    @abstractmethod
    def check_ground_truth(
        self, puzzle_state: Dict[str, Any], candidate_solution: Any
    ) -> Dict[str, Any]:
        pass

    @abstractmethod
    def to_prompt(self, puzzle_state: Dict[str, Any]) -> str:
        pass

    @abstractmethod
    def generate_candidates_pool(
        self, puzzle_state: Dict[str, Any], n: int = 8
    ) -> List[Dict[str, Any]]:
        pass
