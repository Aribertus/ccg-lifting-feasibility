"""Unit tests anchored to the paper's own worked examples:
John-loves-Mary (section 3.1) and the Zeus minimal pair (section 4.3)."""
import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from lambda_norm import (  # noqa: E402
    atomic_predications,
    compare,
    normalize,
)

# --- John loves Mary: canonical vs incremental (type-raised) derivation ----
# canonical:  ((\y x. love(x,y))(mary))(john)
# incremental: the left-to-right derivation builds \p.p(john) then composes:
#   ((\p. p(john)) o (\y x. love(x,y)))(mary)  ==  (\y. (\p.p(john))((\y x.love(x,y))(y)))(mary)
CANONICAL = r"((\y x. love(x,y))(mary))(john)"
# NB: NLTK lambda bodies are maximal — the inner application must be
# explicitly parenthesized or `\y. \P. ...` is read as one binder chain.
INCREMENTAL = r"(\y. ((\P. P(john))((\y2 x. love(x,y2))(y))))(mary)"


def test_derivational_equivalence_jlm():
    c = compare(CANONICAL, INCREMENTAL)
    assert c.level == "STRICT", c
    assert normalize(CANONICAL) == "love(john,mary)"


def test_alpha_insensitivity():
    a = r"\x. \y. love(x, y)"
    b = r"\u. \w. love(u, w)"
    assert compare(a, b).level == "STRICT"


def test_eta():
    a = r"\x. walk(x)"
    b = r"walk"
    assert compare(a, b).level == "STRICT"


def test_genuinely_distinct():
    a = r"love(john, mary)"
    b = r"love(mary, john)"
    assert compare(a, b).level == "DISTINCT"


def test_acconj_near_miss():
    a = r"\P. exists x.(aztec(x) & god(x) & P(x))"
    b = r"\P. exists x.(god(x) & aztec(x) & P(x))"
    c = compare(a, b)
    assert c.level == "ACCONJ"


# --- Zeus prefix (section 4.3): the predication is extractable -------------
ZEUS_PREFIX = r"iota x. (aztec(x) & god(x) & (x = zeus))"
# NLTK's lexpr has no iota; ccg2lambda encodes definites with exists/unique or
# its own operators depending on template; we test the exists rendering.
ZEUS_EXISTS = r"exists x. (aztec(x) & god(x) & eq(x, zeus) & love(x, europa))"


def test_atomic_predications_zeus():
    preds = dict(atomic_predications(ZEUS_EXISTS))
    assert "aztec" in preds and preds["aztec"] == ()  # arg is bound var
    assert ("eq", ("zeus",)) in atomic_predications(ZEUS_EXISTS)
    assert ("love", ("europa",)) in atomic_predications(ZEUS_EXISTS)


def test_atomic_predications_grounded():
    preds = atomic_predications(r"love(john, mary) & brother(jacob, esau)")
    assert ("love", ("john", "mary")) in preds
    assert ("brother", ("jacob", "esau")) in preds
