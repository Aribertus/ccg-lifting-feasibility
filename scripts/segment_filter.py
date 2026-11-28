"""Corpus step 02: segment raw generations into sentences and apply the
pre-registered filters (protocol section 1).

Filters (each rejection is LOGGED with a reason, never silent):
  LEN      not 5..40 whitespace tokens
  INTERROG ends with '?'
  NONDECL  does not end with '.' or '!'  (truncated / headers)
  BULLET   starts with list/markdown markers (-, *, #, digits+'.' , '|')
  CODEURL  contains code/URL/math markers (http, ``` , $, \\, _ , = , { )
  NOCAP    does not start with an uppercase letter or quote+uppercase
  DUP      exact duplicate of an earlier sentence (corpus-wide)

Input : JSONL of generations {gen_id, model, register, topic, text}
Output: corpus JSONL {sent_id, model, register, topic, gen_id, sentence,
        n_tokens} plus a rejection log JSONL.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from syntok import segmenter

BULLET_RE = re.compile(r"^\s*([-*#•|]|\d+[.)]\s)")
CODEURL_RE = re.compile(r"(https?://|```|[$\\{}=_]|\bwww\.)")
CAP_RE = re.compile(r'^["“\'(]*[A-Z]')


def sentences(text: str):
    for para in segmenter.process(text):
        for sent in para:
            yield "".join(tok.spacing + tok.value for tok in sent).strip()


def classify(sent: str, seen: set[str]) -> str | None:
    toks = sent.split()
    if not (5 <= len(toks) <= 40):
        return "LEN"
    if sent.endswith("?"):
        return "INTERROG"
    if not (sent.endswith(".") or sent.endswith("!")):
        return "NONDECL"
    if BULLET_RE.match(sent):
        return "BULLET"
    if CODEURL_RE.search(sent):
        return "CODEURL"
    if not CAP_RE.match(sent):
        return "NOCAP"
    if sent in seen:
        return "DUP"
    return None


def run(in_path: Path, out_path: Path, log_path: Path) -> dict:
    seen: set[str] = set()
    kept = rejected = 0
    reasons: dict[str, int] = {}
    with open(in_path) as fin, open(out_path, "w") as fout, open(
        log_path, "w"
    ) as flog:
        for line in fin:
            gen = json.loads(line)
            for i, sent in enumerate(sentences(gen["text"])):
                reason = classify(sent, seen)
                if reason is None:
                    seen.add(sent)
                    kept += 1
                    fout.write(
                        json.dumps(
                            {
                                "sent_id": f"{gen['gen_id']}:{i}",
                                "model": gen["model"],
                                "register": gen["register"],
                                "topic": gen["topic"],
                                "gen_id": gen["gen_id"],
                                "sentence": sent,
                                "n_tokens": len(sent.split()),
                            }
                        )
                        + "\n"
                    )
                else:
                    rejected += 1
                    reasons[reason] = reasons.get(reason, 0) + 1
                    flog.write(
                        json.dumps(
                            {"gen_id": gen["gen_id"], "reason": reason,
                             "sentence": sent}
                        )
                        + "\n"
                    )
    return {"kept": kept, "rejected": rejected, "reasons": reasons}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("generations", type=Path)
    ap.add_argument("--out", type=Path, default=Path("data/corpus.jsonl"))
    ap.add_argument("--log", type=Path, default=Path("data/rejections.jsonl"))
    args = ap.parse_args()
    stats = run(args.generations, args.out, args.log)
    json.dump(stats, sys.stdout, indent=2)
    print()
