"""H2, amended metric (protocol amendment A2, 2026-11-23): availability of
SATURATED predications.

Why the amendment. The original M-H2b counted a predication as available
when its predicate symbol first appeared in any constituent's partial
semantics. Audit of the full run showed this is dominated by lexical
entries: a noun or verb's own lexical term (lambda x. concrete(x),
lambda y x. love(x,y)) already contains the predicate symbol, so
"availability" reduced to the word's position in the sentence. That says
nothing about composition.

Amended definition. An occurrence of an atomic predication P(a1..ak) in a
constituent's term is SATURATED when none of its arguments is a variable
bound by a lambda (or free): every argument is a constant or a variable
bound by a quantifier inside the term. Lexical entries are therefore never
saturated; saturation happens exactly when composition has supplied the
arguments (e.g. lambda F. exists x.(concrete(x) & F(x)) saturates concrete
at the NP; love(zeus, y) inside exists y.(...) saturates love at the S).

  avail(P) = earliest END position of a constituent whose term contains a
             saturated occurrence of P (matched by predicate name, arity
             and constant arguments)
  lead(P)  = (n_eff - avail(P)) / n_eff, where n_eff excludes trailing
             punctuation (fixes the original final-period artifact)

Two derivation views are reported:
  top1      the parser's 1-best derivation (normal-form, mostly
            right-branching: a LOWER BOUND on incremental availability);
  best_eq   for each predication, the earliest availability over all
            n-best derivations whose final term is STRICT-equal to the
            1-best term (same meaning, different derivation).
Predications are split by arity: 1 (properties: concrete(x)) vs >=2
(relations: love(x,y), in(x,y)). With the event templates, verb arguments
are thematic-role equalities (Subj(e) = x, Acc(e) = y); each is counted as
a two-place relation Role(e, x), saturated when neither e nor x is still
lambda-bound. Punctuation/placeholder symbols (TrueP, True, _COMMA,
_HYPHEN, ...) are excluded; proper names (_John) are kept.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

from nltk.sem.logic import (AbstractVariableExpression, ApplicationExpression,
                            BinaryExpression, EqualityExpression,
                            LambdaExpression, NegatedExpression,
                            VariableBinderExpression)

from lambda_norm import normalize, parse

PUNCT = {".", "!", "?", '"', "'", "''", "``", ")", "”", "’"}
def good_name(name: str) -> bool:
    """Content predicates: '_'-prefixed, excluding all-caps punctuation
    symbols (_COMMA, _HYPHEN, ...). Keeps proper names (_John)."""
    return name.startswith("_") and len(name) > 1 and not name[1:].isupper()


def is_role(name: str) -> bool:
    """Thematic-role functions of the event templates: Subj, Acc, Dat, ..."""
    return name[:1].isupper() and not name.startswith(("True", "False"))


def saturated_preds(sem: str) -> set[tuple]:
    try:
        expr = parse(sem).simplify()
    except Exception:
        return set()
    out: set[tuple] = set()

    def is_bound(a, lam):
        return isinstance(a, AbstractVariableExpression) and a.variable in lam

    def walk(e, lam: frozenset):
        if (isinstance(e, EqualityExpression)
                and isinstance(e.first, ApplicationExpression)
                and isinstance(e.first.function, AbstractVariableExpression)
                and is_role(e.first.function.variable.name)):
            # event-template role: Subj(e) = x  ->  relation Subj(e, x)
            args = [e.first.argument, e.second]
            if not any(is_bound(a, lam) for a in args):
                consts = tuple(sorted(
                    a.variable.name for a in args
                    if isinstance(a, AbstractVariableExpression)
                    and a.variable.name.startswith("_")))
                out.add((e.first.function.variable.name, 2, consts))
            return
        if isinstance(e, LambdaExpression):
            walk(e.term, lam | {e.variable})
        elif isinstance(e, VariableBinderExpression):      # quantifiers, iota
            walk(e.term, lam - {e.variable})
        elif isinstance(e, ApplicationExpression):
            f, args = e, []
            while isinstance(f, ApplicationExpression):
                args.append(f.argument)
                f = f.function
            args.reverse()
            if isinstance(f, AbstractVariableExpression) and good_name(f.variable.name):
                bad = any(is_bound(a, lam) for a in args)
                if not bad:
                    consts = tuple(sorted(
                        a.variable.name for a in args
                        if isinstance(a, AbstractVariableExpression)
                        and a.variable.name.startswith("_")))
                    out.add((f.variable.name, len(args), consts))
            for a in args:
                walk(a, lam)
            if not isinstance(f, AbstractVariableExpression):
                walk(f, lam)
        elif isinstance(e, NegatedExpression):
            walk(e.term, lam)
        elif isinstance(e, BinaryExpression):
            walk(e.first, lam)
            walk(e.second, lam)

    walk(expr, frozenset())
    return out


def availability(cand: dict, n_eff: int, lexical: set | None = None) -> dict[tuple, int]:
    """Earliest end position of a saturated occurrence of each predication.
    If `lexical` is given, it collects predications already saturated in a
    single-token span (a word's own lexical entry, possibly after a unary
    rule): their availability reflects word position, not composition."""
    avail: dict[tuple, int] = {}
    for b, e, sem in sorted(cand["sem_spans"], key=lambda s: (s[1], s[0])):
        preds = saturated_preds(sem)
        if lexical is not None and e - b == 1:
            lexical.update(preds)
        for p in preds:
            if p not in avail:
                avail[p] = min(e, n_eff)
    if cand.get("formula"):
        for p in saturated_preds(cand["formula"]):
            avail.setdefault(p, n_eff)
    return avail


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("parsed_jsonl", type=Path)
    ap.add_argument("--corpus", type=Path, default=Path("data/corpus.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("data/h2v2_leads.jsonl"))
    args = ap.parse_args()
    reg = {}
    if args.corpus.exists():
        for line in args.corpus.open():
            r = json.loads(line)
            reg[r["sent_id"]] = r["register"]

    rows = []
    for line in args.parsed_jsonl.open():
        rec = json.loads(line)
        cands = [c for c in rec["candidates"]
                 if c.get("sem_status") == "success" and c.get("formula")]
        if not cands:
            continue
        toks = rec["tokens"]
        n_eff = len(toks)
        while n_eff > 1 and toks[n_eff - 1] in PUNCT:
            n_eff -= 1
        top = cands[0]
        final = saturated_preds(top["formula"])
        if not final:
            continue
        lexical: set = set()
        a_top = availability(top, n_eff, lexical)
        try:
            top_norm = normalize(top["formula"])
            equals = [c for c in cands[1:] if normalize(c["formula"]) == top_norm]
        except Exception:
            equals = []
        a_eq = dict(a_top)
        for c in equals:
            for p, v in availability(c, n_eff).items():
                if p in a_eq and v < a_eq[p]:
                    a_eq[p] = v
        for p in final:
            t1, te = a_top.get(p, n_eff), a_eq.get(p, n_eff)
            rows.append({"sent_id": rec["sent_id"], "register": reg.get(rec["sent_id"]),
                         "pred": p[0], "arity": p[1], "n_eff": n_eff,
                         "avail_top1": t1, "avail_best_eq": te,
                         "lead_top1": (n_eff - t1) / n_eff,
                         "lead_best_eq": (n_eff - te) / n_eff,
                         "n_equal_derivations": len(equals),
                         "lexically_saturated": p in lexical})
    with args.out.open("w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")

    def summ(sub):
        if not sub:
            return None
        return {"n": len(sub),
                "top1_mean_lead": round(statistics.mean(r["lead_top1"] for r in sub), 3),
                "top1_frac_positive": round(sum(r["lead_top1"] > 0 for r in sub) / len(sub), 3),
                "best_eq_mean_lead": round(statistics.mean(r["lead_best_eq"] for r in sub), 3),
                "best_eq_frac_positive": round(sum(r["lead_best_eq"] > 0 for r in sub) / len(sub), 3),
                "frac_lexically_saturated": round(sum(r["lexically_saturated"] for r in sub) / len(sub), 3)}
        # (same summary restricted to predications that composition saturates)

    by = defaultdict(list)
    for r in rows:
        by[(r["arity"] >= 2, r["register"])].append(r)
    comp = [r for r in rows if not r["lexically_saturated"]]
    out = {"arity_1_properties": summ([r for r in rows if r["arity"] == 1]),
           "arity_2plus_relations": summ([r for r in rows if r["arity"] >= 2]),
           "composed_only_arity_1": summ([r for r in comp if r["arity"] == 1]),
           "composed_only_arity_2plus": summ([r for r in comp if r["arity"] >= 2]),
           "relations_by_register": {g: summ(v) for (rel, g), v in sorted(by.items(), key=lambda x: str(x[0])) if rel}}
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
