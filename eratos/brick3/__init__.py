"""Brick 3: Defeasible legal reasoning."""

from .engine import EratosReasoningEngine
from .context_loader import MaterializedTerritorialContext, TerritorialContextLoader

__all__ = [
    "EratosReasoningEngine",
    "MaterializedTerritorialContext",
    "TerritorialContextLoader",
]
