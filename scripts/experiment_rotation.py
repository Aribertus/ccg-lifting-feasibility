"""H1 and incremental H2 on rotated derivations (Route B', in-house).

For every cached sentence: take depccg's 1-best normal-form derivation,
build its rotated incremental twin (rotate.py), interpret BOTH with the
same ccg2lambda templates, and compare:
  - H1: are the two logical forms equivalent (lambda_norm.compare_pair)?
  - lift: does the rotated derivation still receive semantics?
  - connectedness: share of prefixes that are constituents (M-H2a).
  - H2: availability of saturated predications in each derivation.
Usage: experiment_rotation.py <dir of 1-best XML, e.g. data/onebest> <templates.yaml> <out.jsonl>
"""
import contextlib
import copy
import glob
import io
import json
import logging
import sys
from collections import Counter

from lxml import etree

from depccg.semantics.ccg2lambda.parse import parse as c2l
from lambda_norm import compare_pair
from metrics_h2_v2 import PUNCT, availability, saturated_preds
from parse_io import _trim_leading_junk, read_sentences
from rotate import (check_categories, from_ccg_xml, prefix_constituents,
                    rotate, to_ccg_xml)

logging.getLogger().setLevel(logging.CRITICAL)
cache_dir, templates, out_path = sys.argv[1:4]

doc = etree.Element("root")
sents_el = etree.SubElement(etree.SubElement(doc, "document"), "sentences")
meta = []
for f in sorted(glob.glob(f"{cache_dir}/*.xml")):
    root = etree.fromstring(_trim_leading_junk(open(f, "rb").read()))
    for s in root.iter("sentence"):
        i = len(meta)
        orig = from_ccg_xml(s.find("ccg"))
        rot = rotate(copy.deepcopy(orig), st := {"raised": 0, "rotated": 0})
        new = etree.SubElement(sents_el, "sentence")
        new.append(copy.deepcopy(s.find("tokens")))
        new.append(to_ccg_xml(orig, i, 0))
        new.append(to_ccg_xml(rot, i, 1))
        toks = [t.get("surf") for t in s.find("tokens")]
        n_eff = len(toks)
        while n_eff > 1 and toks[n_eff - 1] in PUNCT:
            n_eff -= 1
        cell = f.split("/")[-1].replace(".xml", "")
        meta.append({"file": f.split("/")[-1], "sent_id": s.get("sent_id"),
                     "model": cell.split("_")[0] if "_" in cell else None,
                     "register": cell.split("_")[1] if "_" in cell else None,
                     "sentence": " ".join(toks),
                     "n_eff": n_eff, **st,
                     "cat_errors": check_categories(rot),
                     "conn_orig": prefix_constituents(orig, n_eff),
                     "conn_rot": prefix_constituents(rot, n_eff)})

with contextlib.redirect_stdout(io.StringIO()):
    xml_str, _ = c2l(doc, templates, nbest=2, ncores=1)
parsed = read_sentences(xml_str)
assert len(parsed) == len(meta)

rows = []
for m, ps in zip(meta, parsed):
    c0, c1 = ps.candidates[0], ps.candidates[1]
    ok0 = c0.sem_status == "success" and bool(c0.formula)
    ok1 = c1.sem_status == "success" and bool(c1.formula)
    m.update(lift_orig=ok0, lift_rot=ok1)
    if ok0 and ok1:
        m["h1"] = compare_pair(c0.formula, c1.formula)
        final = saturated_preds(c0.formula)
        a0 = availability({"sem_spans": c0.sem_spans, "formula": c0.formula}, m["n_eff"])
        a1 = availability({"sem_spans": c1.sem_spans, "formula": c1.formula}, m["n_eff"])
        m["preds"] = [{"pred": p[0], "arity": p[1],
                       "lead_orig": (m["n_eff"] - a0.get(p, m["n_eff"])) / m["n_eff"],
                       "lead_rot": (m["n_eff"] - a1.get(p, m["n_eff"])) / m["n_eff"]}
                      for p in final]
        if m["h1"] != "STRICT":
            m["formula_orig"], m["formula_rot"] = c0.formula, c1.formula
    rows.append(m)

with open(out_path, "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")

n = len(rows)
both = [r for r in rows if r["lift_orig"] and r["lift_rot"]]
print(f"sentences: {n}")
print(f"rotations: {sum(r['rotated'] for r in rows)}, type-raisings: {sum(r['raised'] for r in rows)}, "
      f"sentences with any rotation: {sum(r['rotated'] > 0 for r in rows)}, "
      f"category errors: {sum(len(r['cat_errors']) for r in rows)}")
print(f"connectedness (prefixes that are constituents): normal-form "
      f"{sum(r['conn_orig'] for r in rows) / n:.3f} -> rotated {sum(r['conn_rot'] for r in rows) / n:.3f}")
print(f"lift: normal-form {sum(r['lift_orig'] for r in rows) / n:.3f}, "
      f"rotated {sum(r['lift_rot'] for r in rows) / n:.3f}, both {len(both) / n:.3f}")
print("H1 levels (both lifted):", dict(Counter(r["h1"] for r in both)))
rot_both = [r for r in both if r["rotated"] > 0]
print("H1 levels, sentences actually rotated:", dict(Counter(r["h1"] for r in rot_both)))
for arity, name in ((1, "properties"), (2, "relations")):
    P = [p for r in both for p in r["preds"] if (p["arity"] == 1) == (arity == 1)]
    if P:
        print(f"H2 {name}: n={len(P)} frac positive {sum(p['lead_orig'] > 0 for p in P) / len(P):.3f} "
              f"-> {sum(p['lead_rot'] > 0 for p in P) / len(P):.3f}; mean lead "
              f"{sum(p['lead_orig'] for p in P) / len(P):.3f} -> {sum(p['lead_rot'] for p in P) / len(P):.3f}")
