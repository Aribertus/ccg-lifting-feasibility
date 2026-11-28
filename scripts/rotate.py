"""Tree rotation of depccg normal-form derivations into incremental
(left-branching) derivations, after Stanojevic & Steedman (NAACL 2019).

Two sound rewrites, applied exhaustively, bottom-up:

  R1 (rotation)  [X/Y  [Y/W  W(/Z)]>]   ->  [[X/Y  Y/W]>B  W(/Z)]>
                 forward application/composition over a right branch whose
                 left daughter is a forward functor: the left material is
                 composed first. Category of the top node is unchanged.
  R2 (raising)   [NP  [ (S\\NP)/W  ... ]]<   ->  [ T(NP)=S/(S\\NP)  [...] ]>
                 a backward-applied NP argument of a verb phrase (the
                 subject) is type-raised so that R1 can then compose it with
                 the verb. Restricted to S results: raising a noun phrase
                 over its own post-nominal modifier (NP -> NP/(NP\\NP)) is
                 sound category arithmetic but has no semantic template.

Both rewrites preserve the derivation's lexical categories and its
predicate-argument dependencies, so (by derivational equivalence modulo
composition) the two derivations should receive the same logical form.
Whether ccg2lambda's templates actually deliver that is what H1 tests.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from lxml import etree


# --------------------------------------------------------------------------- #
# categories
# --------------------------------------------------------------------------- #
@dataclass
class Cat:
    base: str = ""          # atomic: base symbol incl. features, e.g. S[dcl=true]
    res: "Cat | None" = None
    slash: str = ""
    arg: "Cat | None" = None

    @property
    def is_functor(self) -> bool:
        return self.res is not None

    def __str__(self) -> str:
        if not self.is_functor:
            return self.base
        def wrap(c):
            return f"({c})" if c.is_functor else str(c)
        return f"{wrap(self.res)}{self.slash}{wrap(self.arg)}"

    def bare(self) -> str:
        """Category string without features, for matching."""
        return re.sub(r"\[[^\]]*\]", "", str(self))


def parse_cat(s: str) -> Cat:
    pos = 0

    def primary() -> Cat:
        nonlocal pos
        if s[pos] == "(":
            pos += 1
            c = expr()
            assert s[pos] == ")", s
            pos += 1
            return c
        start = pos
        while pos < len(s) and s[pos] not in "/\\()":
            if s[pos] == "[":
                pos = s.index("]", pos)
            pos += 1
        return Cat(base=s[start:pos])

    def expr() -> Cat:
        nonlocal pos
        left = primary()
        while pos < len(s) and s[pos] in "/\\":
            sl = s[pos]
            pos += 1
            left = Cat(res=left, slash=sl, arg=primary())
        return left

    c = expr()
    assert pos == len(s), f"trailing input in category {s!r}"
    return c


# --------------------------------------------------------------------------- #
# derivation trees
# --------------------------------------------------------------------------- #
@dataclass
class Node:
    cat: Cat
    rule: str = ""                     # '' for leaves
    kids: list = field(default_factory=list)
    terminal: str = ""                 # token id for leaves
    begin: int = 0
    end: int = 0

    def is_leaf(self):
        return not self.kids


def from_ccg_xml(ccg: etree._Element) -> Node:
    spans = {sp.get("id"): sp for sp in ccg.findall("span")}

    def build(sid: str) -> Node:
        sp = spans[sid]
        n = Node(cat=parse_cat(sp.get("category")), rule=sp.get("rule", ""),
                 terminal=sp.get("terminal", ""),
                 begin=int(sp.get("begin")), end=int(sp.get("end")))
        if sp.get("child"):
            n.kids = [build(c) for c in sp.get("child").split()]
        return n

    return build(ccg.get("root"))


def to_ccg_xml(root: Node, sent_idx: int, ccg_idx: int) -> etree._Element:
    ccg = etree.Element("ccg")
    ccg.set("id", f"s{sent_idx}_ccg{ccg_idx}")
    counter = [0]

    def emit(n: Node) -> str:
        sid = f"s{sent_idx}_r{ccg_idx}sp{counter[0]}"
        counter[0] += 1
        el = etree.SubElement(ccg, "span")
        el.set("category", str(n.cat))
        el.set("id", sid)
        if n.is_leaf():
            el.set("terminal", n.terminal)
        else:
            el.set("child", " ".join(emit(k) for k in n.kids))
            el.set("rule", n.rule)
        el.set("begin", str(n.begin))
        el.set("end", str(n.end))
        return sid

    root_id = emit(root)
    ccg.set("root", root_id)
    ccg[0].set("root", "true")
    return ccg


# --------------------------------------------------------------------------- #
# rewrites
# --------------------------------------------------------------------------- #
FORWARD = {"fa", "fc"}


def _r1(n: Node) -> bool:
    """[X/Y [Y/W W(/Z)]] -> [[X/Y Y/W]>B W(/Z)]"""
    if n.rule not in FORWARD or len(n.kids) != 2:
        return False
    L, R = n.kids
    if R.rule not in FORWARD or len(R.kids) != 2:
        return False
    R1, R2 = R.kids
    if not (L.cat.is_functor and L.cat.slash == "/"
            and R1.cat.is_functor and R1.cat.slash == "/"
            and R1.cat.res.bare() == L.cat.arg.bare()):
        return False
    comp = Node(cat=Cat(res=L.cat.res, slash="/", arg=R1.cat.arg), rule="fc",
                kids=[L, R1], begin=L.begin, end=R1.end)
    n.kids = [comp, R2]
    n.rule = R.rule            # fa if R was application, fc if composition
    return True


def _r2(n: Node) -> bool:
    """[NP [(X\\NP)/W ...]<]  ->  [T(NP) [...]]>  when R is a forward split."""
    if n.rule != "ba" or len(n.kids) != 2:
        return False
    L, R = n.kids
    if not (not L.cat.is_functor and L.cat.bare() == "NP"
            and R.cat.is_functor and R.cat.slash == "\\"
            and R.cat.arg.bare() == "NP"
            and not R.cat.res.is_functor and R.cat.res.bare() == "S"
            and R.rule in FORWARD and len(R.kids) == 2
            and R.kids[0].cat.is_functor and R.kids[0].cat.slash == "/"):
        return False
    raised = Node(cat=Cat(res=R.cat.res, slash="/", arg=R.cat), rule="tr",
                  kids=[L], begin=L.begin, end=L.end)
    n.kids = [raised, R]
    n.rule = "fa"
    return True


def rotate(n: Node, stats: dict) -> Node:
    """Bottom-up, exhaustive: make every rotatable region left-branching."""
    n.kids = [rotate(k, stats) for k in n.kids]
    changed = True
    while changed:
        changed = False
        if _r2(n):
            stats["raised"] += 1
            changed = True
        if _r1(n):
            stats["rotated"] += 1
            n.kids[0] = rotate(n.kids[0], stats)   # new left node may rotate too
            changed = True
    return n


def prefix_constituents(root: Node, n_eff: int) -> float:
    """Share of prefixes w1..k (k = 1..n_eff) that are single constituents
    of the derivation: genuine incremental connectedness (M-H2a)."""
    starts_at_0 = set()

    def walk(n):
        if n.begin == 0:
            starts_at_0.add(n.end)
        for k in n.kids:
            walk(k)

    walk(root)
    return sum(1 for k in range(1, n_eff + 1) if k in starts_at_0) / n_eff


def check_categories(n: Node) -> list[str]:
    """Sanity check of every forward application/composition in the tree."""
    errs = []

    def walk(x):
        if len(x.kids) == 2 and x.rule in FORWARD:
            L, R = x.kids
            if not (L.cat.is_functor and L.cat.slash == "/"):
                errs.append(f"{x.rule}: left {L.cat} not a forward functor")
            elif x.rule == "fa" and L.cat.arg.bare() != R.cat.bare():
                errs.append(f"fa: {L.cat} + {R.cat}")
            elif x.rule == "fc" and not (R.cat.is_functor
                                         and L.cat.arg.bare() == R.cat.res.bare()):
                errs.append(f"fc: {L.cat} + {R.cat}")
        for k in x.kids:
            walk(k)

    walk(n)
    return errs
