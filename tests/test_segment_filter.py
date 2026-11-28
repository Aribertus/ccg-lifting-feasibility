import json
import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from segment_filter import classify, sentences, run  # noqa: E402


def test_segmentation_basic():
    text = ("Urban beekeeping has grown steadily in Milan. Hives now sit on "
            "several rooftops downtown! Is that safe? Yes.")
    sents = list(sentences(text))
    assert len(sents) == 4
    assert sents[0].startswith("Urban beekeeping")


def test_filters():
    seen = set()
    assert classify("Too short here.", seen) == "LEN"
    assert classify("Is urban beekeeping safe for crowded city rooftops?", seen) == "INTERROG"
    assert classify("- a bullet point with several more words here.", seen) == "BULLET"
    assert classify("See https://example.com for the details on this topic.", seen) == "CODEURL"
    ok = "Urban beekeeping has grown steadily across many European cities."
    assert classify(ok, seen) is None
    seen.add(ok)
    assert classify(ok, seen) == "DUP"


def test_run_end_to_end(tmp_path):
    gens = tmp_path / "gens.jsonl"
    rec = {
        "gen_id": "M1:R1:t01:0",
        "model": "M1",
        "register": "R1",
        "topic": "urban beekeeping",
        "text": ("Urban beekeeping has grown steadily in Milan over the past "
                 "decade. Hives now sit on rooftops across the city centre. "
                 "Why does this matter for the neighbours living nearby? "
                 "See https://example.com for several further details on this."),
    }
    gens.write_text(json.dumps(rec) + "\n")
    out, log = tmp_path / "c.jsonl", tmp_path / "r.jsonl"
    stats = run(gens, out, log)
    assert stats["kept"] == 2
    assert stats["reasons"].get("INTERROG") == 1
    assert stats["reasons"].get("CODEURL") == 1
    rows = [json.loads(l) for l in out.read_text().splitlines()]
    assert all(r["model"] == "M1" and r["register"] == "R1" for r in rows)
