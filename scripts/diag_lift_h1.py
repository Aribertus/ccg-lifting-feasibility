"""Diagnostics for the full run (writes data/results/diag.json):
  1. why lift fails: per sentence, the 1-best candidate's semantic status
     (success / failed / missing) and whether the formula is readable by
     the NLTK logic parser used in our metrics; by register; samples of
     each failure kind with the error text.
  2. whether ANY of the n-best candidates lifts when the 1-best does not.
  3. a random sample of DISTINCT spurious H1 pairs, with the first point
     where their normalized forms diverge, and UNPARSEABLE examples.
"""
import json
import random
import difflib
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from lambda_norm import compare_pair, normalize, parse

random.seed(7)
reg = {json.loads(l)["sent_id"]: json.loads(l)["register"]
       for l in open("data/corpus.jsonl")}
sub = {json.loads(l)["sent_id"] for l in open("data/subsample.jsonl")}

kinds = Counter()
kinds_by_reg = defaultdict(Counter)
samples = defaultdict(list)
nltk_errors = Counter()
any_lift_when_top_fails = 0
top_fails = 0
h1_distinct, h1_unparse = [], []

for line in open("data/parsed.jsonl"):
    rec = json.loads(line)
    sid = rec["sent_id"]
    cands = rec["candidates"]
    sent = " ".join(rec["tokens"])
    top = cands[0] if cands else None
    if top is None:
        k = "no_candidate"
    elif top.get("sem_status") != "success" or not top.get("formula"):
        k = f"sem_{top.get('sem_status')}"
    else:
        try:
            normalize(top["formula"])
            k = "lift_ok"
        except Exception as exc:
            k = "nltk_unreadable"
            msg = str(exc).splitlines()[0][:90]
            nltk_errors[msg.split(":")[0][:60]] += 1
            if len(samples[k]) < 25:
                samples[k].append({"sent": sent[:160], "error": msg,
                                   "formula": top["formula"][:300]})
    kinds[k] += 1
    kinds_by_reg[reg.get(sid)][k] += 1
    if k not in ("lift_ok", "nltk_unreadable") and len(samples[k]) < 25:
        samples[k].append({"sent": sent[:160],
                           "n_candidates": len(cands),
                           "statuses": Counter(c.get("sem_status") for c in cands)})
    if k != "lift_ok":
        top_fails += 1
        for c in cands[1:]:
            if c.get("sem_status") == "success" and c.get("formula"):
                try:
                    normalize(c["formula"]); any_lift_when_top_fails += 1; break
                except Exception:
                    pass
    if sid in sub and rec.get("nbest_used", 25) != 1:
        ok = [c for c in cands if c.get("sem_status") == "success" and c.get("formula")]
        for a, b in combinations(ok, 2):
            if a["supertags"] != b["supertags"]:
                continue
            lvl = compare_pair(a["formula"], b["formula"])
            if lvl == "DISTINCT" and random.random() < 0.02 and len(h1_distinct) < 30:
                na, nb = normalize(a["formula"]), normalize(b["formula"])
                sm = difflib.SequenceMatcher(None, na, nb)
                op = next(o for o in sm.get_opcodes() if o[0] != "equal")
                h1_distinct.append({"sent": sent[:160],
                                    "A": na[max(0, op[1]-60):op[2]+60],
                                    "B": nb[max(0, op[3]-60):op[4]+60]})
            if lvl == "UNPARSEABLE" and len(h1_unparse) < 10:
                h1_unparse.append({"sent": sent[:120], "A": a["formula"][:250]})

out = {"lift_kinds": dict(kinds),
       "lift_kinds_by_register": {r: dict(c) for r, c in sorted(kinds_by_reg.items())},
       "nltk_error_types": dict(nltk_errors.most_common(15)),
       "top_fails": top_fails,
       "of_which_another_nbest_candidate_lifts": any_lift_when_top_fails,
       "samples": samples,
       "h1_distinct_spurious_samples": h1_distinct,
       "h1_unparseable_samples": h1_unparse}
Path("data/results/diag.json").write_text(json.dumps(out, indent=1, default=str))
print(json.dumps({k: out[k] for k in ("lift_kinds", "nltk_error_types", "top_fails",
                  "of_which_another_nbest_candidate_lifts")}, indent=1))
