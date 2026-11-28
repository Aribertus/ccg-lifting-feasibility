"""Fixture-driven tests of the XML reader and the H1/H2 metric cores,
anchored to the paper's John-loves-Mary example: two candidate derivations
(canonical application-only vs type-raised left-branching) that MUST land
in one semantic class (spurious pair), plus the availability-lead metric
on span-level partial semantics."""
import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from parse_io import read_sentences  # noqa: E402
from metrics_h1 import classify_pairs  # noqa: E402
from metrics_h2 import availability_leads  # noqa: E402

FIXTURE = b"""<root><document><sentences>
<sentence>
 <tokens>
  <token id="s0_0" surf="John"/><token id="s0_1" surf="loves"/>
  <token id="s0_2" surf="Mary"/>
 </tokens>
 <ccg id="s0_ccg0" root="s0_sp0" score="-0.1">
  <span id="s0_sp0" category="S[dcl]" begin="0" end="3" child="s0_sp1 s0_sp2" rule="ba"/>
  <span id="s0_sp1" category="NP" begin="0" end="1" terminal="s0_0"/>
  <span id="s0_sp2" category="S[dcl]\\NP" begin="1" end="3" child="s0_sp3 s0_sp4" rule="fa"/>
  <span id="s0_sp3" category="(S[dcl]\\NP)/NP" begin="1" end="2" terminal="s0_1"/>
  <span id="s0_sp4" category="NP" begin="2" end="3" terminal="s0_2"/>
 </ccg>
 <ccg id="s0_ccg1" root="s0_sp5" score="-0.2">
  <span id="s0_sp5" category="S[dcl]" begin="0" end="3" child="s0_sp6 s0_sp9" rule="fa"/>
  <span id="s0_sp6" category="S[dcl]/NP" begin="0" end="2" child="s0_sp7 s0_sp8" rule="fc"/>
  <span id="s0_sp7" category="S[dcl]/(S[dcl]\\NP)" begin="0" end="1" terminal="s0_0"/>
  <span id="s0_sp8" category="(S[dcl]\\NP)/NP" begin="1" end="2" terminal="s0_1"/>
  <span id="s0_sp9" category="NP" begin="2" end="3" terminal="s0_2"/>
 </ccg>
 <semantics status="success" ccg_id="s0_ccg0" root="s0_sp0">
  <span id="s0_sp0" sem="love(john,mary)"/>
  <span id="s0_sp1" sem="john"/>
  <span id="s0_sp2" sem="\\x. love(x,mary)"/>
 </semantics>
 <semantics status="success" ccg_id="s0_ccg1" root="s0_sp5">
  <span id="s0_sp5" sem="(\\y. ((\\P. P(john))((\\y2 x. love(x,y2))(y))))(mary)"/>
  <span id="s0_sp6" sem="\\y. love(john,y)"/>
 </semantics>
</sentence>
</sentences></document></root>"""


def _parsed():
    sents = read_sentences(FIXTURE)
    assert len(sents) == 1
    return sents[0]


def test_reader_candidates_and_supertags():
    ps = _parsed()
    assert ps.tokens == ["John", "loves", "Mary"]
    assert len(ps.candidates) == 2
    c0, c1 = ps.candidates
    assert c0.supertags == ["NP", "(S[dcl]\\NP)/NP", "NP"]
    assert c1.supertags[0] == "S[dcl]/(S[dcl]\\NP)"  # type-raised subject
    assert c0.root_cat == "S[dcl]" and c1.root_cat == "S[dcl]"
    assert c0.formula == "love(john,mary)"
    assert c1.formula is not None and c1.sem_status == "success"


def test_h1_pair_classification():
    ps = _parsed()
    pairs = classify_pairs(ps)
    assert len(pairs) == 1
    (kind, level) = pairs[0]["kind"], pairs[0]["level"]
    # different supertag sequences (type raising) -> GENUINE lexical pair,
    # yet derivational equivalence predicts the same normalized term:
    assert kind == "genuine"
    assert level == "STRICT"


def test_h1_spurious_detection():
    ps = _parsed()
    # force equal supertags to exercise the spurious branch
    ps.candidates[1].supertags = list(ps.candidates[0].supertags)
    pairs = classify_pairs(ps)
    assert pairs[0]["kind"] == "spurious"
    assert pairs[0]["level"] == "STRICT"


def test_h2_availability_lead():
    ps = _parsed()
    # top-1 candidate; partial sem over span (1,3) carries love(..,mary)
    leads = availability_leads(ps.candidates[0], ps.n_tokens)
    # predication love(john, mary): fully constant-grounded only at the
    # root span (end=3) -> lead 0; the fixture has no early nominal
    # predication, so we assert the mechanism, not a positive lead:
    assert leads and all(0.0 <= rec["lead"] <= 1.0 for rec in leads)
    aztec_like = availability_leads_from_spans(
        [(0, 4, "exists x.(aztec(x) & god(x) & eq(x, zeus))"),
         (0, 7, "exists x.(aztec(x) & god(x) & eq(x, zeus) & love(x, europa))")],
        "exists x.(aztec(x) & god(x) & eq(x, zeus) & love(x, europa))", 7)
    by_pred = {r["pred"]: r for r in aztec_like}
    assert by_pred[("eq", ("zeus",))]["avail"] == 4          # mid-sentence!
    assert abs(by_pred[("eq", ("zeus",))]["lead"] - 3 / 7) < 1e-9
    assert by_pred[("love", ("europa",))]["avail"] == 7       # closes the sentence


from metrics_h2 import availability_leads_from_spans  # noqa: E402
