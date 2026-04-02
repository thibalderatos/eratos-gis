"""
ERATOS — Brique 6: Z3 Constraint Solver

Prend un AST Program (issu du DSL) et le résout via Z3.
Retourne un SolverResult structuré, audit-friendly.

Architecture:
  ExprCompiler  — traduit les expressions DSL en termes Z3
  Z3Solver      — construit le problème Z3, résout, extrait le modèle
  SolverResult  — résultat structuré (FEASIBLE | INFEASIBLE | UNBOUNDED)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

import z3

from .dsl import Constraint, Objective, Program, VarDecl


# ════════════════════════════════════════════════════════════════
# RESULT TYPES
# ════════════════════════════════════════════════════════════════

class SolveStatus(Enum):
    FEASIBLE    = "feasible"
    INFEASIBLE  = "infeasible"   # cas inconstructible
    UNBOUNDED   = "unbounded"    # objectif non borné


@dataclass
class SolverResult:
    status: SolveStatus
    values: dict[str, float] = field(default_factory=dict)
    objective_value: Optional[float] = None
    objective_variable: Optional[str] = None
    active_constraints: list[str] = field(default_factory=list)
    violated_constraints: list[str] = field(default_factory=list)
    audit_trail: list[str] = field(default_factory=list)

    def is_feasible(self) -> bool:
        return self.status == SolveStatus.FEASIBLE

    def to_dict(self) -> dict:
        return {
            "status": self.status.value,
            "values": self.values,
            "objective": {
                "variable": self.objective_variable,
                "value": self.objective_value,
            } if self.objective_variable else None,
            "active_constraints": self.active_constraints,
            "violated_constraints": self.violated_constraints,
            "audit_trail": self.audit_trail,
        }


# ════════════════════════════════════════════════════════════════
# EXPRESSION COMPILER DSL → Z3
# ════════════════════════════════════════════════════════════════

class ExprCompiler:
    """
    Compile une expression DSL (string) en expression Z3.
    Supporte : +, -, *, /, max(...), min(...), constantes, variables.
    """

    def __init__(self, z3_vars: dict[str, z3.ArithRef]):
        self._vars = z3_vars

    def compile(self, expr: str) -> z3.ArithRef:
        # Normaliser max/min en appels Python pour eval sécurisé
        expr = self._normalize(expr)
        env = {name: var for name, var in self._vars.items()}
        env["max"] = z3.If   # on remplace après
        try:
            return self._eval(expr, env)
        except Exception as e:
            raise ValueError(f"Impossible de compiler l'expression {expr!r}: {e}") from e

    def _normalize(self, expr: str) -> str:
        # max(a, b) → __z3max__(a, b)
        expr = re.sub(r'\bmax\s*\(', '__z3max__(', expr)
        expr = re.sub(r'\bmin\s*\(', '__z3min__(', expr)
        return expr

    def _eval(self, expr: str, env: dict) -> z3.ArithRef:
        z3_vars = self._vars

        def __z3max__(a, b):
            return z3.If(a >= b, a, b)

        def __z3min__(a, b):
            return z3.If(a <= b, a, b)

        local_env = dict(env)
        local_env["__z3max__"] = __z3max__
        local_env["__z3min__"] = __z3min__

        # eval avec un namespace limité aux variables Z3 + helpers
        return eval(expr, {"__builtins__": {}}, local_env)  # noqa: S307


# ════════════════════════════════════════════════════════════════
# Z3 SOLVER
# ════════════════════════════════════════════════════════════════

class Z3Solver:
    """
    Résout un Program DSL via Z3.

    Stratégie d'optimisation :
      Z3 est un SAT/SMT solver, pas un optimiseur LP natif.
      On utilise z3.Optimize() qui supporte maximize/minimize sur des Real.
    """

    def solve(self, program: Program) -> SolverResult:
        audit: list[str] = []

        # ── 1. Créer les variables Z3 ────────────────────────────
        z3_vars: dict[str, z3.ArithRef] = {}
        for v in program.variables:
            zv = z3.Real(v.name)
            z3_vars[v.name] = zv
            audit.append(f"var {v.name} ∈ [{v.lo}, {v.hi}]")

        opt = z3.Optimize()

        # ── 2. Bornes des variables ──────────────────────────────
        for v in program.variables:
            opt.add(z3_vars[v.name] >= v.lo)
            opt.add(z3_vars[v.name] <= v.hi)

        # ── 3. Compiler et ajouter les contraintes ───────────────
        compiler = ExprCompiler(z3_vars)
        constraint_exprs: dict[str, z3.BoolRef] = {}

        for c in program.constraints:
            try:
                lhs = compiler.compile(c.lhs)
                rhs = compiler.compile(c.rhs)
                expr = self._rel_to_z3(lhs, c.rel, rhs)
                opt.add(expr)
                constraint_exprs[c.name] = expr
                audit.append(f"constraint {c.name}: {c.lhs} {c.rel} {c.rhs}")
            except Exception as e:
                audit.append(f"[ERREUR] constraint {c.name}: {e}")

        # ── 4. Objectif ──────────────────────────────────────────
        obj_handle = None
        if program.objective:
            obj = program.objective
            if obj.variable not in z3_vars:
                audit.append(f"[ERREUR] variable objectif inconnue: {obj.variable}")
            else:
                if obj.direction == "maximize":
                    obj_handle = opt.maximize(z3_vars[obj.variable])
                else:
                    obj_handle = opt.minimize(z3_vars[obj.variable])
                audit.append(f"objective: {obj.direction} {obj.variable}")

        # ── 5. Résolution ────────────────────────────────────────
        status = opt.check()

        if status == z3.unsat:
            audit.append("→ INFEASIBLE : aucune solution ne satisfait toutes les contraintes")
            return SolverResult(
                status=SolveStatus.INFEASIBLE,
                audit_trail=audit,
                violated_constraints=[c.name for c in program.constraints],
            )

        if status == z3.unknown:
            audit.append("→ UNBOUNDED ou timeout Z3")
            return SolverResult(status=SolveStatus.UNBOUNDED, audit_trail=audit)

        # ── 6. Extraire le modèle ────────────────────────────────
        model = opt.model()
        values: dict[str, float] = {}
        for v in program.variables:
            z3val = model[z3_vars[v.name]]
            if z3val is not None:
                values[v.name] = float(z3.RealVal(z3val).as_decimal(6).rstrip("?"))
            else:
                values[v.name] = 0.0

        # Valeur objectif
        obj_value = None
        obj_var_name = None
        if program.objective and program.objective.variable in values:
            obj_var_name = program.objective.variable
            obj_value = values[obj_var_name]

        audit.append(f"→ FEASIBLE : {values}")

        return SolverResult(
            status=SolveStatus.FEASIBLE,
            values=values,
            objective_value=obj_value,
            objective_variable=obj_var_name,
            active_constraints=[c.name for c in program.constraints],
            audit_trail=audit,
        )

    @staticmethod
    def _rel_to_z3(lhs: z3.ArithRef, rel: str, rhs: z3.ArithRef) -> z3.BoolRef:
        if rel == ">=":
            return lhs >= rhs
        if rel == "<=":
            return lhs <= rhs
        if rel == "==":
            return lhs == rhs
        if rel == ">":
            return lhs > rhs
        if rel == "<":
            return lhs < rhs
        raise ValueError(f"Opérateur inconnu: {rel!r}")


# ════════════════════════════════════════════════════════════════
# INTERFACE PUBLIQUE
# ════════════════════════════════════════════════════════════════

class EratosConstraintEngine:
    """Point d'entrée unique de la brique 6."""

    def __init__(self):
        self._solver = Z3Solver()

    def solve(self, program: Program) -> SolverResult:
        return self._solver.solve(program)

    def solve_dsl(self, dsl_text: str) -> SolverResult:
        from .dsl import parse
        program = parse(dsl_text)
        return self._solver.solve(program)


# ════════════════════════════════════════════════════════════════
# CAS DÉMONSTRATEUR — "Parcelle de l'Enfer"
# Parcelle 320m², zone villa VD, contraintes cumulées
# ════════════════════════════════════════════════════════════════

PARCELLE_ENFER_DSL = """
# Parcelle de l'Enfer — VD zone villa, 320m², forêt adjacente
# Objectif : maximiser la surface de plancher brute (SBP)

var H        [0..7]       # hauteur max zone villa VD
var D        [0..30]      # recul limite parcelle
var SBP      [0..5000]    # surface de plancher brute
var plot_area [320..320]  # parcelle fixée à 320m²
var IUS      [0.4..0.4]   # IUS communal fixé (PGA)

# Contraintes légales
constraint height_limit:   H <= 7
constraint setback_legal:  D >= max(4.0, H / 3)
constraint footprint_ius:  SBP <= IUS * plot_area
constraint forest_buffer:  D >= 6

# Contrainte physique
constraint sbp_positive:   SBP >= 0

maximize SBP
"""

if __name__ == "__main__":
    from .dsl import parse

    print("═" * 60)
    print("  ERATOS Brique 6 — Parcelle de l'Enfer")
    print("═" * 60)

    engine = EratosConstraintEngine()
    result = engine.solve_dsl(PARCELLE_ENFER_DSL)

    print(f"\nStatut : {result.status.value.upper()}")
    if result.is_feasible():
        print("\nValeurs optimales :")
        for k, v in result.values.items():
            print(f"  {k:12s} = {v:.3f}")
        if result.objective_value is not None:
            print(f"\n  → maximize {result.objective_variable} = {result.objective_value:.3f}")
    print("\nAudit trail :")
    for line in result.audit_trail:
        print(f"  {line}")
