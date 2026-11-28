"""Why does ccg2lambda fail on 60% of 1-best parses? (writes
data/results/13_semfail.json)

1. Lift rate on the 500-sentence subsample for both template sets, from the
   parses already on disk (1-best candidate has semantics status success).
2. Re-parses 15 random sentences whose 1-best failed with the primary
   templates, at 1-best, once per template set, KEEPING depccg's error log,
   and tallies the exception messages ccg2lambda reports.
"""
import json
import os
import random
import re
import signal
import subprocess
from collections import Counter
from pathlib import Path

import yaml

from parse_io import read_sentences
from run_parse import depccg_cmd

cfg = yaml.safe_load(open("config.yaml"))
pcfg = cfg["parser"]
EVENT = "/opt/ccg2lambda/en/semantic_templates_en_event.yaml"
TEMPLATES = {"primary": pcfg["templates"], "event": EVENT}


def top_ok(rec):
    c = rec["candidates"]
    return bool(c) and c[0].get("sem_status") == "success" and bool(c[0].get("formula"))


out = {"subsample_lift_rate": {}}
for name, path in (("primary", "data/parsed_sub.jsonl"),
                   ("event", "data/parsed_sub_event.jsonl")):
    recs = [json.loads(l) for l in open(path)]
    out["subsample_lift_rate"][name] = round(sum(map(top_ok, recs)) / len(recs), 3)

text = {json.loads(l)["sent_id"]: json.loads(l)["sentence"]
        for l in open("data/corpus.jsonl")}
failed = [json.loads(l)["sent_id"] for l in open("data/parsed.jsonl")
          if not top_ok(json.loads(l))]
random.seed(3)
sample = random.sample(failed, 15)
sents = [text[s] for s in sample]

out["reparse_sample"] = {}
for name, tpl in TEMPLATES.items():
    cmd = depccg_cmd(pcfg) + ["--nbest", "1", "--format", "jigg_xml_ccg2lambda",
                              "--semantic-templates", tpl,
                              "--root-cats", pcfg["root_cats_full"], "--tokenize"]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, start_new_session=True)
    try:
        so, se = p.communicate("\n".join(sents).encode() + b"\n", timeout=600)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        so, se = p.communicate()
    err = se.decode(errors="replace")
    msgs = re.findall(r"An error occurred: (.*)", err)
    kinds = Counter(re.sub(r"\d+", "N", m)[:120] for m in msgs)
    try:
        parsed = read_sentences(so)
        ok = sum(1 for ps in parsed if ps.candidates
                 and ps.candidates[0].sem_status == "success")
    except Exception as exc:
        parsed, ok = [], f"unreadable: {exc}"
    out["reparse_sample"][name] = {
        "sentences": len(sents), "lifted": ok,
        "error_messages": dict(kinds.most_common()),
        "stderr_tail": err.strip().splitlines()[-3:] if not msgs else []}
out["sample_sentences"] = sents
Path("data/results/13_semfail.json").write_text(json.dumps(out, indent=1))
print(json.dumps({k: out[k] for k in ("subsample_lift_rate", "reparse_sample")}, indent=1))
