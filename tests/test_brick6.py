"""Tests Brique 6 — Regulatory DSL + Constraint Solver."""

from __future__ import annotations

import pytest

from eratos.brick6 import (
    EratosConstraintEngine,
    SolveStatus,
    parse,
)
from eratos.brick6.solver import PARCELLE_ENFER_DSL


@pytest.fixture
def engine() -> EratosConstraintEngine:
    return EratosConstraintEngine()


# ════════════════════════════════════════════════════════════════
# TEST 1 — Parse DSL
# ════════════════════════════════════════════════════════════════

def test_parse_dsl_variables():
    dsl = """
    var H [0..10]
    var SBP [0..5000]
    constraint c1: H <= 10
    maximize SBP
    """
    prog = parse(dsl)
    names = {v.name for v in prog.variables}
    assert "H" in names
    assert "SBP" in names
    assert prog.variables[0].lo == 0.0
    assert prog.variables[0].hi == 10.0


def test_parse_dsl_constraints():
    dsl = """
    var H [0..10]
    var D [0..20]
    constraint setback: D >= max(5.0, H / 2)
    """
    prog = parse(dsl)
    assert len(prog.constraints) == 1
    c = prog.constraints[0]
    assert c.name == "setback"
    assert c.rel == ">="
    assert "max" in c.rhs or "max" in c.lhs or "max" in c.rhs


def test_parse_dsl_objective():
    dsl = """
    var H [0..10]
    constraint c1: H <= 10
    maximize H
    """
    prog = parse(dsl)
    assert prog.objective is not None
    assert prog.objective.direction == "maximize"
    assert prog.objective.variable == "H"


# ════════════════════════════════════════════════════════════════
# TEST 2 — Solveur : solution faisable simple
# ════════════════════════════════════════════════════════════════

def test_solver_feasible(engine):
    dsl = """
    var H [0..10]
    var D [0..20]
    constraint height_limit: H <= 8
    constraint setback: D >= 4
    maximize H
    """
    result = engine.solve_dsl(dsl)
    assert result.status == SolveStatus.FEASIBLE
    assert result.values["H"] == pytest.approx(8.0, abs=1e-3)
    assert result.values["D"] >= 4.0 - 1e-3


# ════════════════════════════════════════════════════════════════
# TEST 3 — Solution impossible (infeasible)
# ════════════════════════════════════════════════════════════════

def test_solver_infeasible(engine):
    """Contraintes contradictoires : H >= 20 et H <= 10."""
    dsl = """
    var H [0..30]
    constraint min_height: H >= 20
    constraint max_height: H <= 10
    maximize H
    """
    result = engine.solve_dsl(dsl)
    assert result.status == SolveStatus.INFEASIBLE
    assert not result.is_feasible()


def test_solver_infeasible_forest_and_plot(engine):
    """Parcelle trop petite : recul forêt 6m impossible sur 5m de largeur."""
    dsl = """
    var D [0..4]
    constraint forest_buffer: D >= 6
    maximize D
    """
    result = engine.solve_dsl(dsl)
    assert result.status == SolveStatus.INFEASIBLE


# ════════════════════════════════════════════════════════════════
# TEST 4 — Optimisation hauteur
# ════════════════════════════════════════════════════════════════

def test_optimize_height(engine):
    """Maximize H sous contrainte zone villa VD (7m max)."""
    dsl = """
    var H [0..7]
    var D [0..20]
    constraint height_limit: H <= 7
    constraint setback: D >= max(4.0, H / 3)
    maximize H
    """
    result = engine.solve_dsl(dsl)
    assert result.status == SolveStatus.FEASIBLE
    assert result.objective_variable == "H"
    assert result.objective_value == pytest.approx(7.0, abs=1e-3)


def test_optimize_height_with_setback_constraint(engine):
    """H limité indirectement par recul : D bornée à 6m → H max = 18m mais borné à 10."""
    dsl = """
    var H [0..10]
    var D [4..6]
    constraint setback: D >= max(4.0, H / 2)
    maximize H
    """
    result = engine.solve_dsl(dsl)
    assert result.status == SolveStatus.FEASIBLE
    # H/2 <= D_max=6 → H <= 12, mais borné à 10
    assert result.objective_value == pytest.approx(10.0, abs=1e-3)


# ════════════════════════════════════════════════════════════════
# TEST 5 — Optimisation SBP
# ════════════════════════════════════════════════════════════════

def test_optimize_sbp(engine):
    """Maximize SBP sous IUS 0.4 et plot_area 320m²."""
    dsl = """
    var SBP      [0..5000]
    var plot_area [320..320]
    var IUS      [0.4..0.4]
    constraint footprint: SBP <= IUS * plot_area
    constraint sbp_positive: SBP >= 0
    maximize SBP
    """
    result = engine.solve_dsl(dsl)
    assert result.status == SolveStatus.FEASIBLE
    # IUS 0.4 * 320 = 128m²
    assert result.objective_value == pytest.approx(128.0, abs=1e-2)


def test_optimize_sbp_with_forest_buffer(engine):
    """Parcelle de l'Enfer : SBP max sous toutes contraintes cumulées."""
    result = EratosConstraintEngine().solve_dsl(PARCELLE_ENFER_DSL)
    assert result.status == SolveStatus.FEASIBLE
    # IUS 0.4 * 320 = 128m²
    assert result.objective_value == pytest.approx(128.0, abs=1e-2)
    assert result.values["D"] >= 6.0 - 1e-3   # forest_buffer actif
