"""Normalization and equivalence of ccg2lambda logical forms (metric H1),
plus atomic-predication extraction (metric H2).

Equivalence is decided at three declared levels (protocol amendment A1):

  ILL_TYPED  one or both terms fail a well-formedness check: a lambda in
             boolean position (conjunct / negand / quantifier-body
             conjunct), the signature of ccg2lambda composition failure
             on non-canonical derivations. Such pairs are excluded from
             the invariance rate and reported as the template-failure
             rate.
  STRICT     identical canonical form after beta, eta, alpha.
  REWRITE    identical after additionally applying rewrite system R:
               R1 TrueP-elimination   (drop TrueP conjuncts)
               R2 equality-elimination exists v.(v = c & phi) -> phi[v:=c]
               R3 entity-collapse      exists v.(p(v) & phi) -> phi[v:=p]
                                       only for p attested as a constant
                                       in either term of the pair
             Each rewrite preserves the standard ccg2lambda naming
             convention (a proper-noun predicate holds exactly of its
             homonymous constant); R is confluent on these forms in
             practice and applied to a fixed point.
  DISTINCT   none of the above: a genuine analysis divergence.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from nltk.sem.logic import (
    AbstractVariableExpression,
    AndExpression,
    ApplicationExpression,
    BinaryExpression,
    EqualityExpression,
    ExistsExpression,
    Expression,
    LambdaExpression,
    NegatedExpression,
    Variable,
    VariableBinderExpression,
)

_LEXPR = Expression.fromstring
TRUEP = "TrueP"


def parse(formula: str) -> Expression:
    return _LEXPR(formula)


# --------------------------------------------------------------------------- #
# core normalization: eta, alpha, conjunct sorting
# --------------------------------------------------------------------------- #
def eta_reduce(expr: Expression) -> Expression:
    def once(e: Expression) -> Expression:
        if isinstance(e, LambdaExpression):
            body = once(e.term)
            if (
                isinstance(body, ApplicationExpression)
                and isinstance(body.argument, AbstractVariableExpression)
                and body.argument.variable == e.variable
                and e.variable not in body.function.free()
            ):
                return once(body.function)
            return e.__class__(e.variable, body)
        if isinstance(e, VariableBinderExpression):
            return e.__class__(e.variable, once(e.term))
        if isinstance(e, ApplicationExpression):
            return ApplicationExpression(once(e.function), once(e.argument))
        if isinstance(e, NegatedExpression):
            return NegatedExpression(once(e.term))
        if isinstance(e, BinaryExpression):
            return e.__class__(once(e.first), once(e.second))
        return e

    prev, cur = None, expr
    while prev is None or str(prev) != str(cur):
        prev, cur = cur, once(cur)
    return cur


def alpha_canonical(expr: Expression) -> Expression:
    counter = {"n": 0}

    def fresh() -> Variable:
        counter["n"] += 1
        return Variable(f"v{counter['n']}")

    def walk(e: Expression, env: dict) -> Expression:
        if isinstance(e, VariableBinderExpression):
            new = fresh()
            env2 = dict(env)
            env2[e.variable] = new
            return e.__class__(new, walk(e.term, env2))
        if isinstance(e, ApplicationExpression):
            return ApplicationExpression(
                walk(e.function, env), walk(e.argument, env))
        if isinstance(e, NegatedExpression):
            return NegatedExpression(walk(e.term, env))
        if isinstance(e, BinaryExpression):
            return e.__class__(walk(e.first, env), walk(e.second, env))
        if isinstance(e, AbstractVariableExpression):
            if e.variable in env:
                return e.__class__(env[e.variable])
            return e
        return e

    return walk(expr, {})


def _flatten_and(x: Expression) -> list[Expression]:
    if isinstance(x, AndExpression):
        return _flatten_and(x.first) + _flatten_and(x.second)
    return [x]


def _rebuild_and(parts: list[Expression]) -> Expression:
    if not parts:
        return parse(TRUEP)
    out = parts[0]
    for p in parts[1:]:
        out = AndExpression(out, p)
    return out


def _sort_conjuncts(e: Expression) -> Expression:
    def rec(x: Expression) -> Expression:
        if isinstance(x, AndExpression):
            parts = sorted((rec(p) for p in _flatten_and(x)), key=str)
            return _rebuild_and(list(parts))
        if isinstance(x, VariableBinderExpression):
            return x.__class__(x.variable, rec(x.term))
        if isinstance(x, ApplicationExpression):
            return ApplicationExpression(rec(x.function), rec(x.argument))
        if isinstance(x, NegatedExpression):
            return NegatedExpression(rec(x.term))
        if isinstance(x, BinaryExpression):
            return x.__class__(rec(x.first), rec(x.second))
        return x

    return rec(e)


def _walk_map(x: Expression, f) -> Expression:
    x2 = f(x)
    if x2 is not x:
        return _walk_map(x2, f)
    if isinstance(x, VariableBinderExpression):
        return x.__class__(x.variable, _walk_map(x.term, f))
    if isinstance(x, ApplicationExpression):
        return ApplicationExpression(
            _walk_map(x.function, f), _walk_map(x.argument, f))
    if isinstance(x, NegatedExpression):
        return NegatedExpression(_walk_map(x.term, f))
    if isinstance(x, BinaryExpression):
        return x.__class__(_walk_map(x.first, f), _walk_map(x.second, f))
    return x


# --------------------------------------------------------------------------- #
# rewrite system R (protocol amendment A1)
# --------------------------------------------------------------------------- #
def drop_truep(e: Expression) -> Expression:
    def f(x):
        if isinstance(x, AndExpression):
            parts = [p for p in _flatten_and(x) if str(p) != TRUEP]
            if len(parts) != len(_flatten_and(x)):
                return _rebuild_and(parts)
        return x
    return _walk_map(e, f)


def elim_equality(e: Expression) -> Expression:
    def f(x):
        if isinstance(x, ExistsExpression):
            v = x.variable
            parts = _flatten_and(x.term)
            for p in parts:
                if (isinstance(p, EqualityExpression)
                        and isinstance(p.first, AbstractVariableExpression)
                        and p.first.variable == v
                        and isinstance(p.second, AbstractVariableExpression)):
                    rest = [q for q in parts if q is not p]
                    if rest:
                        return _rebuild_and(rest).replace(v, p.second)
                    return parse(TRUEP)
        return x
    return _walk_map(e, f)


def constants_of(e: Expression) -> set[str]:
    out: set[str] = set()

    def rec(x):
        if isinstance(x, ApplicationExpression):
            args, f = [], x
            while isinstance(f, ApplicationExpression):
                args.append(f.argument)
                f = f.function
            for a in args:
                if isinstance(a, AbstractVariableExpression) \
                        and a.variable.name.startswith("_"):
                    out.add(a.variable.name)
                rec(a)
            rec(f)
        elif isinstance(x, VariableBinderExpression):
            rec(x.term)
        elif isinstance(x, NegatedExpression):
            rec(x.term)
        elif isinstance(x, BinaryExpression):
            rec(x.first)
            rec(x.second)
            for side in (x.first, x.second):
                if isinstance(side, AbstractVariableExpression) \
                        and side.variable.name.startswith("_"):
                    out.add(side.variable.name)

    rec(e)
    return out


def collapse_entities(e: Expression, entity_syms: set[str]) -> Expression:
    def f(x):
        if isinstance(x, ExistsExpression):
            v = x.variable
            parts = _flatten_and(x.term)
            for p in parts:
                if (isinstance(p, ApplicationExpression)
                        and isinstance(p.function, AbstractVariableExpression)
                        and p.function.variable.name in entity_syms
                        and isinstance(p.argument, AbstractVariableExpression)
                        and p.argument.variable == v):
                    rest = [q for q in parts if q is not p]
                    if rest:
                        return _rebuild_and(rest).replace(v, p.function)
                    return parse(TRUEP)
        return x
    return _walk_map(e, f)


def ill_typed(e: Expression) -> bool:
    """True when a lambda occurs in boolean position: the signature of
    ccg2lambda composition failure on non-canonical derivations."""
    bad = {"f": False}

    def rec(x, under_bool):
        if isinstance(x, LambdaExpression):
            if under_bool:
                bad["f"] = True
            rec(x.term, False)
        elif isinstance(x, AndExpression):
            rec(x.first, True)
            rec(x.second, True)
        elif isinstance(x, VariableBinderExpression):
            rec(x.term, True)
        elif isinstance(x, ApplicationExpression):
            rec(x.function, False)
            rec(x.argument, False)
        elif isinstance(x, NegatedExpression):
            rec(x.term, True)
        elif isinstance(x, BinaryExpression):
            rec(x.first, True)
            rec(x.second, True)

    rec(e, False)
    return bad["f"]


# --------------------------------------------------------------------------- #
# public comparison API
# --------------------------------------------------------------------------- #
def normalize(formula: str) -> str:
    """Canonical form: beta -> eta -> alpha (no rewrites)."""
    expr = parse(formula).simplify()
    expr = eta_reduce(expr)
    expr = alpha_canonical(expr)
    return str(expr)


def normalize_acconj(formula: str) -> str:
    expr = parse(formula).simplify()
    expr = eta_reduce(expr)
    expr = _sort_conjuncts(expr)
    expr = alpha_canonical(expr)
    return str(expr)


@dataclass
class Comparison:
    level: str  # STRICT | ACCONJ | DISTINCT | UNPARSEABLE
    canon_a: str | None = None
    canon_b: str | None = None


def compare(fa: str, fb: str) -> Comparison:
    """Legacy two-level comparison (kept for H2 and tests)."""
    try:
        na, nb = normalize(fa), normalize(fb)
    except Exception:
        return Comparison("UNPARSEABLE")
    if na == nb:
        return Comparison("STRICT", na, nb)
    try:
        if normalize_acconj(fa) == normalize_acconj(fb):
            return Comparison("ACCONJ", na, nb)
    except Exception:
        return Comparison("UNPARSEABLE", na, nb)
    return Comparison("DISTINCT", na, nb)


def _canon(e: Expression) -> str:
    """Order-insensitive canonical form: alpha-rename, sort conjuncts, and
    repeat to a fixed point (sorting must not depend on the arbitrary
    names of bound variables, so renaming comes first)."""
    cur = alpha_canonical(e)
    for _ in range(6):
        nxt = alpha_canonical(_sort_conjuncts(cur))
        if str(nxt) == str(cur):
            break
        cur = nxt
    return str(cur)


def compare_pair(fa: str, fb: str) -> str:
    """Four-level H1 comparison: ILL_TYPED | STRICT | REWRITE | DISTINCT
    (or UNPARSEABLE). The rewrite system R is applied to a fixed point,
    with entity evidence pooled from both terms (R3)."""
    if fa == fb:
        return "STRICT"          # identical output (even if unreadable)
    try:
        ea, eb = parse(fa).simplify(), parse(fb).simplify()
    except Exception:
        return "UNPARSEABLE"
    if ill_typed(ea) or ill_typed(eb):
        return "ILL_TYPED"
    ea, eb = eta_reduce(ea), eta_reduce(eb)
    if _canon(ea) == _canon(eb):
        return "STRICT"
    try:
        ea, eb = drop_truep(ea), drop_truep(eb)
        prev = None
        while prev != (str(ea), str(eb)):
            prev = (str(ea), str(eb))
            ea, eb = elim_equality(ea), elim_equality(eb)
            ents = constants_of(ea) | constants_of(eb)
            ea, eb = collapse_entities(ea, ents), collapse_entities(eb, ents)
            ea, eb = drop_truep(ea), drop_truep(eb)
        ra, rb = _canon(ea), _canon(eb)
    except Exception:
        return "UNPARSEABLE"
    return "REWRITE" if ra == rb else "DISTINCT"


# --------------------------------------------------------------------------- #
# atomic predications (feeds metric M-H2b, availability lead)
# --------------------------------------------------------------------------- #
_CONST = re.compile(r"^_?[A-Za-z]")


def atomic_predications(formula: str) -> list[tuple[str, tuple[str, ...]]]:
    """Return (predicate, constant-args) for every application P(c1..cn)
    in the normalized term whose function head is a constant.  Bound
    variables among the arguments are dropped; a predication is reported
    once per distinct (pred, args) pair."""
    expr = alpha_canonical(eta_reduce(parse(formula).simplify()))
    found: set[tuple[str, tuple[str, ...]]] = set()

    def head_and_args(e: ApplicationExpression):
        f, args = e, []
        while isinstance(f, ApplicationExpression):
            args.append(f.argument)
            f = f.function
        return f, list(reversed(args))

    def walk(e: Expression):
        if isinstance(e, ApplicationExpression):
            f, args = head_and_args(e)
            if isinstance(f, AbstractVariableExpression) and _CONST.match(
                f.variable.name
            ) and not f.variable.name.startswith("v"):
                consts = tuple(
                    a.variable.name
                    for a in args
                    if isinstance(a, AbstractVariableExpression)
                    and not a.variable.name.startswith("v")
                    and _CONST.match(a.variable.name)
                )
                found.add((f.variable.name, consts))
            for a in args:
                walk(a)
            walk(f) if not isinstance(f, AbstractVariableExpression) else None
        elif isinstance(e, VariableBinderExpression):
            walk(e.term)
        elif isinstance(e, NegatedExpression):
            walk(e.term)
        elif isinstance(e, BinaryExpression):
            walk(e.first)
            walk(e.second)

    walk(expr)
    return sorted(found)
