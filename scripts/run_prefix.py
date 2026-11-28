"""Step 03b (Route A): prefix re-parsing for M-H2a/M-H2c.

For each sentence of the H1/H2 subsample, every prefix w1..t (t=2..n-1)
is parsed independently with a PERMISSIVE root-category list (documented
approximation: the parser must still commit to a listed root, so the
list in config.yaml covers the functional categories prefixes typically
take; prefixes it cannot span under that list are recorded NO_SPAN, and
the list itself is part of the method statement).

Batches are capped at 20 prefixes per depccg call (depccg forks a pool,
which can deadlock after PyTorch is loaded, for larger batches; see
run_parse.py) and each call runs under a timeout in its own process
group. A batch that fails is retried prefix by prefix, so one slow prefix
costs only itself. Progress is appended to --out batch by batch, so a
rerun resumes.

Output per prefix: {sent_id, t, status, root_cat, supertags}.
metrics_h2_prefix.py then computes:
  M-H2a connectedness = share of prefixes with a single spanning category
  M-H2c stability     = share of prefixes whose supertags over w1..t equal
                        the final parse's supertags over the same tokens
                        (supertag-stability proxy for reanalysis; Route B,
                        when available, measures rotation events exactly)
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import yaml

from parse_io import read_sentences
from run_parse import DEPCCG_INPROCESS_MAX, call_depccg, depccg_cmd


def run_batch(cmd, jobs, timeout):
    """Parse prefix texts in one depccg call. (parsed list, '') or (None, reason)."""
    text = "\n".join(j[2] for j in jobs) + "\n"
    out, reason = call_depccg(cmd, text, timeout)
    if out is None:
        return None, reason
    try:
        parsed = read_sentences(out)
    except Exception as exc:
        return None, f"unreadable output: {exc}"[:200]
    if len(parsed) != len(jobs):
        return None, f"returned {len(parsed)} of {len(jobs)}"
    return parsed, ""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=Path("config.yaml"))
    ap.add_argument("--subsample", type=Path,
                    default=Path("data/subsample.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("data/prefixes.jsonl"))
    ap.add_argument("--batch", type=int, default=DEPCCG_INPROCESS_MAX)
    ap.add_argument("--timeout", type=float, default=140,
                    help="seconds per batch call")
    ap.add_argument("--timeout-single", type=float, default=60,
                    help="seconds per single-prefix retry after a batch fails")
    args = ap.parse_args()
    args.batch = max(1, min(args.batch, DEPCCG_INPROCESS_MAX))
    cfg = yaml.safe_load(args.config.read_text())
    pcfg = cfg["parser"]

    jobs: list[tuple[str, int, str]] = []  # (sent_id, t, prefix_text)
    for line in args.subsample.open():
        rec = json.loads(line)
        toks = rec["sentence"].split()
        for t in range(2, len(toks)):
            jobs.append((rec["sent_id"], t, " ".join(toks[:t])))

    done: set[tuple[str, int]] = set()
    if args.out.exists():
        for line in args.out.open():
            r = json.loads(line)
            done.add((r["sent_id"], r["t"]))
    jobs = [j for j in jobs if (j[0], j[1]) not in done]
    print(f"{len(jobs)} prefixes to parse ({len(done)} already done)",
          flush=True)

    cmd = depccg_cmd(pcfg) + [
        "--nbest", "1", "--format", "jigg_xml",
        "--root-cats", pcfg["root_cats_prefix"], "--tokenize",
    ]
    t_start = time.time()
    n_batches = (len(jobs) + args.batch - 1) // args.batch
    with args.out.open("a") as fout:
        for bi, i in enumerate(range(0, len(jobs), args.batch), 1):
            chunk = jobs[i: i + args.batch]
            parsed, reason = run_batch(cmd, chunk, args.timeout)
            aligned = parsed is not None
            if not aligned:
                # retry the prefixes one by one rather than losing the batch
                parsed = []
                for job in chunk:
                    one, r1 = run_batch(cmd, [job], args.timeout_single)
                    parsed.append(one[0] if one else r1)
            for (sid, t, _), ps in zip(chunk, parsed):
                if isinstance(ps, str) or not ps.candidates:
                    fout.write(json.dumps({
                        "sent_id": sid, "t": t, "status": "NO_SPAN",
                        **({"reason": ps} if isinstance(ps, str) else {})})
                        + "\n")
                    continue
                c = ps.candidates[0]
                fout.write(json.dumps({
                    "sent_id": sid, "t": t, "status": "SPAN",
                    "root_cat": c.root_cat, "supertags": c.supertags,
                }) + "\n")
            fout.flush()
            if bi % 25 == 0 or bi == n_batches or not aligned:
                el = (time.time() - t_start) / 60
                print(f"prefix batch {bi}/{n_batches}"
                      f"{'' if aligned else '  (FAILED: ' + reason + ')'}"
                      f"; {el:.1f} min elapsed", flush=True)


if __name__ == "__main__":
    main()
