import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from lambda_norm import compare_pair  # noqa: E402

ZEUS_A = r"exists x.(_greek(x) & _god(x) & _zeus(x) & TrueP & exists z1.((z1 = _europa) & TrueP & _love(x,_europa)))"
ZEUS_B = r"exists x.(TrueP & _god(x) & _greek(x) & _zeus(x) & exists z2.(TrueP & _europa(z2) & _love(x,z2)))"
ILL    = r"exists v1.((v1 = _europa) & \P.exists v3.(P(v3) & _europa(v3)))"

def test_rewrite_merges_entity_variants():
    assert compare_pair(ZEUS_A, ZEUS_B) == "REWRITE"

def test_illtyped_detected():
    assert compare_pair(ZEUS_A, ILL) == "ILL_TYPED"

def test_distinct_preserved():
    a = r"_be(x,_jacob) & _brother(x) & _of(x,_esau)"
    b = r"_be(_esau,_jacob) & _brother(x) & _of(x,_esau)"
    assert compare_pair(a, b) == "DISTINCT"

def test_strict_still_strict():
    assert compare_pair(r"_love(_john,_mary)", r"_love(_john,_mary)") == "STRICT"
