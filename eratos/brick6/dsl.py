"""
ERATOS — Brique 6: Regulatory DSL + Constraint Solver
DSL minimal pour déclarer contraintes légales suisses et les résoudre via Z3.

Grammaire DSL (EBNF simplifié):
  program    := statement+
  statement  := var_decl | constraint | objective
  var_decl   := "var" NAME bounds?
  bounds     := "[" NUMBER ".." NUMBER "]"
  constraint := "constraint" NAME ":" expr rel expr
  objective  := "maximize" NAME | "minimize" NAME
  rel        := ">=" | "<=" | "==" | ">" | "<"
  expr       := term (("+" | "-") term)*
  term       := factor (("*" | "/") factor)*
  factor     := NUMBER | NAME | "max(" expr "," expr ")" | "min(" expr "," expr ")" | "(" expr ")"

Exemple:
  var H [0..30]
  var D [0..50]
  var SBP [0..5000]
  var plot_area [200..200]
  constraint height_limit: H <= 10
  constraint setback: D >= max(5.0, H / 2)
  constraint footprint: SBP <= 0.6 * plot_area
  maximize SBP
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional


# ════════════════════════════════════════════════════════════════
# AST NODES
# ════════════════════════════════════════════════════════════════

@dataclass
class VarDecl:
    name: str
    lo: float = 0.0
    hi: float = 1e6

@dataclass
class Constraint:
    name: str
    lhs: str   # expression source (left)
    rel: str   # ">=" | "<=" | "==" | ">" | "<"
    rhs: str   # expression source (right)

@dataclass
class Objective:
    direction: str   # "maximize" | "minimize"
    variable: str

@dataclass
class Program:
    variables: list[VarDecl] = field(default_factory=list)
    constraints: list[Constraint] = field(default_factory=list)
    objective: Optional[Objective] = None


# ════════════════════════════════════════════════════════════════
# TOKENIZER
# ════════════════════════════════════════════════════════════════

_TOKEN_RE = re.compile(
    r"\s*(?:"
    r"(var|constraint|maximize|minimize|max|min)(?![A-Za-z0-9_])"  # keywords (word boundary)
    r"|([A-Za-z_][A-Za-z0-9_]*)"                  # identifiers
    r"|(-?\d+(?:\.\d+)?)"                          # numbers
    r"|(\[|\.\.|\]|\(|\)|,|>=|<=|==|>|<|[+\-*/:])"# operators/punct
    r")\s*"
)

def _tokenize(text: str) -> list[str]:
    tokens = []
    for line in text.splitlines():
        line = line.split("#")[0].strip()   # strip comments
        if not line:
            continue
        pos = 0
        while pos < len(line):
            m = _TOKEN_RE.match(line, pos)
            if not m:
                raise SyntaxError(f"Token inattendu à la position {pos}: {line[pos:]!r}")
            tok = next(g for g in m.groups() if g is not None)
            tokens.append(tok)
            pos = m.end()
    return tokens


# ════════════════════════════════════════════════════════════════
# PARSER
# ════════════════════════════════════════════════════════════════

class _Parser:
    def __init__(self, tokens: list[str]):
        self._t = tokens
        self._i = 0

    def _peek(self) -> Optional[str]:
        return self._t[self._i] if self._i < len(self._t) else None

    def _consume(self, expected: Optional[str] = None) -> str:
        tok = self._t[self._i]
        if expected is not None and tok != expected:
            raise SyntaxError(f"Attendu {expected!r}, obtenu {tok!r}")
        self._i += 1
        return tok

    def _is_number(self, s: str) -> bool:
        try:
            float(s)
            return True
        except ValueError:
            return False

    # ── expression collector (returns raw source string) ─────────

    def _collect_expr(self, stop_tokens: set[str]) -> str:
        """Collecte les tokens jusqu'au premier token stop (gère les parenthèses)."""
        depth = 0
        parts: list[str] = []
        while self._peek() is not None:
            tok = self._peek()
            if tok == "(" or tok == "[":
                depth += 1
            elif tok == ")" or tok == "]":
                if depth == 0:
                    break
                depth -= 1
            elif tok in stop_tokens and depth == 0:
                break
            parts.append(self._consume())
        return " ".join(parts)

    # ── statement parsers ─────────────────────────────────────────

    def parse_program(self) -> Program:
        prog = Program()
        while self._peek() is not None:
            tok = self._peek()
            if tok == "var":
                prog.variables.append(self._parse_var())
            elif tok == "constraint":
                prog.constraints.append(self._parse_constraint())
            elif tok in ("maximize", "minimize"):
                prog.objective = self._parse_objective()
            else:
                raise SyntaxError(f"Statement inattendu: {tok!r}")
        return prog

    def _parse_var(self) -> VarDecl:
        self._consume("var")
        name = self._consume()
        lo, hi = 0.0, 1e6
        if self._peek() == "[":
            self._consume("[")
            lo = float(self._consume())
            self._consume("..")
            hi = float(self._consume())
            self._consume("]")
        return VarDecl(name=name, lo=lo, hi=hi)

    def _parse_constraint(self) -> Constraint:
        self._consume("constraint")
        name = self._consume()   # constraint name
        self._consume(":")
        rels = {">=", "<=", "==", ">", "<"}
        lhs = self._collect_expr(rels)
        rel = self._consume()
        rhs = self._collect_expr(set())   # jusqu'à fin de ligne (EOF ou prochain keyword)
        # Trim trailing keywords that belong to next statement
        rhs_tokens = rhs.split()
        cutoff = len(rhs_tokens)
        for kw in ("var", "constraint", "maximize", "minimize"):
            if kw in rhs_tokens:
                cutoff = min(cutoff, rhs_tokens.index(kw))
                # push back consumed tokens
        rhs = " ".join(rhs_tokens[:cutoff])
        # Rewind parser if we over-consumed
        leftover = rhs_tokens[cutoff:]
        self._t = self._t[:self._i] + leftover + self._t[self._i:]
        return Constraint(name=name, lhs=lhs.strip(), rel=rel, rhs=rhs.strip())

    def _parse_objective(self) -> Objective:
        direction = self._consume()
        variable = self._consume()
        return Objective(direction=direction, variable=variable)


def parse(dsl_text: str) -> Program:
    """Point d'entrée public : parse un programme DSL et retourne un AST Program."""
    tokens = _tokenize(dsl_text)
    return _Parser(tokens).parse_program()
