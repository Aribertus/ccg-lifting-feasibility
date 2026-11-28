"""H2 — prefix availability.

M-H2b (headline): availability lead per atomic predication. A predication
p of the sentence's final logical form is AVAILABLE at prefix length t
when some constituent span [b, e) with e <= t already carries p in its
partial semantics — read directly from the span-level `sem` annotations
that ccg2lambda attaches to every node of the derivation. This is the
structural availability of the paper's section 4.5, measured on the
parser's own partial terms (left-to-right connectability is Route B's
refinement; span-based availability is exact for the constituents the
derivation actually builds).

  avail(p) = min { e : span (b, e, sem) with p in preds(sem) }
  lead(p)  = (n_tokens - avail(p)) / n_tokens          in [0, 1]

M-H2a (connectedness) and M-H2c (stability) are computed by
metrics_h2_prefix.py from run_prefix.py's Route-A output.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from lambda_norm import atomic_predications
from parse_io import Candidate, ParsedSentence


def availability_leads_from_spans(
    sem_spans: list[tuple[int, int, str]],
    root_formula: str,
    n_tokens: int,
) -> list[dict]:
    try:
        final_preds = atomic_predications(root_formula)
    except Exception:
        return []
    avail: dict[tuple, int] = {}
    for b, e, sem in sorted(sem_spans, key=lambda s: (s[1], s[0])):
        try:
            preds = atomic_predications(sem)
        except Exception:
            continue
        for p in preds:
            if p in final_preds and p not in avail:
                avail[p] = e
    out = []
    for p in final_preds:
        a = avail.get(p, n_tokens)  # worst case: only at completion
        out.append({"pred": p, "avail": a,
                    "lead": (n_tokens - a) / n_tokens if n_tokens else 0.0})
    return out


def availability_leads(cand: Candidate, n_tokens: int) -> list[dict]:
    if cand.sem_status != "success" or not cand.formula:
        return []
    spans = list(cand.sem_spans)
    # the root span may or may not be in sem_spans; ensure it is considered
    spans.append((0, n_tokens, cand.formula))
    return availability_leads_from_spans(spans, cand.formula, n_tokens)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("parsed_jsonl", type=Path)
    ap.add_argument("--out", type=Path, default=Path("data/h2_leads.jsonl"))
    args = ap.parse_args()

    n_preds = 0
    lead_sum = 0.0
    positive = 0
    with open(args.parsed_jsonl) as fin, open(args.out, "w") as fout:
        for line in fin:
            rec = json.loads(line)
            ps = ParsedSentence(
                tokens=rec["tokens"],
                candidates=[Candidate(**c) for c in rec["candidates"]],
            )
            if not ps.candidates:
                continue
            top = ps.candidates[0]
            for r in availability_leads(top, ps.n_tokens):
                n_preds += 1
                lead_sum += r["lead"]
                positive += r["lead"] > 0
                fout.write(json.dumps({
                    "sent_id": rec["sent_id"],
                    "pred": list(r["pred"][0:1]) + [list(r["pred"][1])],
                    "avail": r["avail"], "lead": r["lead"],
                    "n_tokens": ps.n_tokens,
                }) + "\n")

    print(json.dumps({
        "n_predications": n_preds,
        "M_H2b_mean_lead": (lead_sum / n_preds) if n_preds else None,
        "M_H2b_frac_positive": (positive / n_preds) if n_preds else None,
    }, indent=2))


if __name__ == "__main__":
    main()
