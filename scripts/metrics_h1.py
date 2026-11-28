"""H1 — term invariance across derivations (protocol amendment A1).

For each parsed sentence with >=2 semantically-successful candidates,
classify every candidate pair:
  kind  : spurious (identical supertag sequence) | genuine (otherwise)
  level : ILL_TYPED | STRICT | REWRITE | DISTINCT | UNPARSEABLE
          (lambda_norm.compare_pair; REWRITE = equal under the declared
          rewrite system R: TrueP-elim, equality-elim, entity-collapse)

Reported:
  M-H1a-strict   invariance of spurious pairs at STRICT
  M-H1a          invariance of WELL-TYPED spurious pairs at STRICT+REWRITE
                 (the amended primary metric)
  M-H1-illtyped  fraction of spurious pairs involving an ill-typed term
                 (the template composition-failure rate)
  M-H1b          distribution over genuine pairs (residue analysis)
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

from lambda_norm import compare_pair, normalize
from parse_io import Candidate, ParsedSentence


def classify_pairs(ps: ParsedSentence) -> list[dict]:
    ok = [c for c in ps.candidates
          if c.sem_status == "success" and c.formula]
    out = []
    for a, b in combinations(ok, 2):
        kind = "spurious" if a.supertags == b.supertags else "genuine"
        level = compare_pair(a.formula, b.formula)
        out.append({"a": a.ccg_id, "b": b.ccg_id, "kind": kind,
                    "level": level})
    return out


def semantic_classes(ps: ParsedSentence) -> int:
    canon = set()
    for c in ps.candidates:
        if c.sem_status == "success" and c.formula:
            try:
                canon.add(normalize(c.formula))
            except Exception:
                canon.add(f"UNPARSEABLE::{c.ccg_id}")
    return len(canon)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("parsed_jsonl", type=Path)
    ap.add_argument("--out", type=Path, default=Path("data/h1_pairs.jsonl"))
    args = ap.parse_args()

    agg: Counter = Counter()
    n_sent = n_reduced = 0
    with open(args.parsed_jsonl) as fin, open(args.out, "w") as fout:
        for line in fin:
            rec = json.loads(line)
            n_sent += 1
            if rec.get("nbest_used", 25) == 1:
                n_reduced += 1  # 25-best exceeded its budget: no pairs
                continue
            ps = ParsedSentence(
                tokens=rec["tokens"],
                candidates=[Candidate(**c) for c in rec["candidates"]],
            )
            for p in classify_pairs(ps):
                agg[(p["kind"], p["level"])] += 1
                fout.write(json.dumps({"sent_id": rec["sent_id"], **p}) + "\n")

    def tot(kind, levels):
        return sum(v for (k, l), v in agg.items()
                   if k == kind and l in levels)

    sp_all = tot("spurious", {"ILL_TYPED", "STRICT", "REWRITE",
                              "DISTINCT", "UNPARSEABLE"})
    sp_welltyped = tot("spurious", {"STRICT", "REWRITE", "DISTINCT"})
    sp_eq = tot("spurious", {"STRICT", "REWRITE"})
    print(json.dumps({
        "sentences": n_sent,
        "sentences_reduced_to_1best_excluded": n_reduced,
        "pairs_by_kind_level": {f"{k}/{l}": v
                                for (k, l), v in sorted(agg.items())},
        "M_H1a_strict":
            (tot("spurious", {"STRICT"}) / sp_welltyped)
            if sp_welltyped else None,
        "M_H1a_welltyped_rewrite":
            (sp_eq / sp_welltyped) if sp_welltyped else None,
        "M_H1_illtyped_rate":
            (tot("spurious", {"ILL_TYPED"}) / sp_all) if sp_all else None,
    }, indent=2))


if __name__ == "__main__":
    main()
