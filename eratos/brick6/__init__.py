"""Eratos Brique 6 — Regulatory DSL + Constraint Solver."""

from .contextual_dsl import build_regulatory_envelope_dsl
from .dsl import Constraint, Objective, Program, VarDecl, parse
from .solver import EratosConstraintEngine, SolveStatus, SolverResult

__all__ = [
    "build_regulatory_envelope_dsl",
    "parse",
    "Program",
    "VarDecl",
    "Constraint",
    "Objective",
    "EratosConstraintEngine",
    "SolverResult",
    "SolveStatus",
]
