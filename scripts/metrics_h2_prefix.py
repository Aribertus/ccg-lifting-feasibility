"""M-H2a / M-H2c from Route-A prefix output (run_prefix.py) joined with
the full-sentence parses (parsed.jsonl)."""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefixes", type=Path, default=Path("data/prefixes.jsonl"))
    ap.add_argument("--parsed", type=Path, default=Path("data/parsed.jsonl"))
    args = ap.parse_args()

    final_tags: dict[str, list[str]] = {}
    for line in args.parsed.open():
        rec = json.loads(line)
        if rec["candidates"]:
            final_tags[rec["sent_id"]] = rec["candidates"][0]["supertags"]

    per_sent = defaultdict(lambda: {"span": 0, "total": 0, "stable": 0,
                                    "stable_total": 0})
    for line in args.prefixes.open():
        p = json.loads(line)
        s = per_sent[p["sent_id"]]
        s["total"] += 1
        if p["status"] == "SPAN":
            s["span"] += 1
            ft = final_tags.get(p["sent_id"])
            if ft and len(p["supertags"]) <= len(ft):
                s["stable_total"] += 1
                if p["supertags"] == ft[: len(p["supertags"])]:
                    s["stable"] += 1

    tot = sum(s["total"] for s in per_sent.values())
    span = sum(s["span"] for s in per_sent.values())
    st_tot = sum(s["stable_total"] for s in per_sent.values())
    st = sum(s["stable"] for s in per_sent.values())
    print(json.dumps({
        "n_prefixes": tot,
        "M_H2a_connectedness": span / tot if tot else None,
        "M_H2c_supertag_stability": st / st_tot if st_tot else None,
        "note": ("Route A: connectedness under a permissive root list; "
                 "stability via supertag-prefix agreement with the final "
                 "parse. Route B (incremental parser) refines both."),
    }, indent=2))


if __name__ == "__main__":
    main()
