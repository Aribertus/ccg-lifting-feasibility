"""Re-apply ccg2lambda semantics to the CACHED parse trees with another
template set, without re-parsing (amendment A3, 2026-11-24).

The full-corpus parse (run_parse.py) cached every depccg output under
data/parses/<cell>/. Syntax does not depend on the semantic templates, so
switching templates only requires re-running ccg2lambda on those trees.
This walks the cache exactly as run_parse.py did (same chunking, same
splits, same 1-best fallbacks), strips the old <semantics> elements,
re-applies semantics with --templates to the 1-best tree of every
sentence (H2 and H3 use the 1-best only; H1 is deferred to Route B), and
writes a parsed.jsonl-format file.

No PyTorch is loaded (depccg's semantics package does not import it), so
cells are processed in parallel safely.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import logging
import os
import time
from concurrent.futures import ProcessPoolExecutor
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

import yaml
from lxml import etree

from parse_io import _trim_leading_junk, read_sentences
from run_parse import Parser, depccg_cmd

TEMPLATES = None


class ResemParser(Parser):
    def _try(self, sents, cmd, timeout, xml_path):
        if xml_path.with_suffix(".fail").exists():
            return None, "cached failure", 0.0
        if not xml_path.exists():
            return None, "not in cache", 0.0
        from depccg.semantics.ccg2lambda.parse import parse as c2l
        root = etree.fromstring(_trim_leading_junk(xml_path.read_bytes()))
        for s in root.iter("sentence"):
            for sem in s.findall("semantics"):
                s.remove(sem)
        t0 = time.time()
        with contextlib.redirect_stdout(io.StringIO()):
            xml_str, _ = c2l(root, TEMPLATES, nbest=1, ncores=1)
        parsed = read_sentences(xml_str)
        if len(parsed) != len(sents):
            return None, f"cache has {len(parsed)} of {len(sents)}", 0.0
        return parsed, "", time.time() - t0


def do_cell(job):
    (model, reg), sents, outdir, pcfg, templates = job
    global TEMPLATES
    TEMPLATES = templates
    logging.getLogger().setLevel(logging.CRITICAL)  # ccg2lambda logs whole trees
    p = ResemParser(depccg_cmd(pcfg), pcfg, templates, 0, 0, 0)
    cache_dir = Path(outdir) / f"{model}_{reg}"
    rows = []
    with contextlib.redirect_stdout(io.StringIO()):
        for i in range(0, len(sents), 20):
            for sid, ps, nb in p.parse(sents[i:i + 20], cache_dir):
                rows.append({"sent_id": sid, "tokens": ps.tokens,
                             "nbest_used": 1, "semantics": "resemantized_1best",
                             "candidates": [asdict(c) for c in ps.candidates[:1]]})
    return (model, reg), rows, p.failures


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=Path("config.yaml"))
    ap.add_argument("--corpus", type=Path, default=Path("data/corpus.jsonl"))
    ap.add_argument("--outdir", type=Path, default=Path("data/parses"))
    ap.add_argument("--templates", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    args = ap.parse_args()
    pcfg = yaml.safe_load(args.config.read_text())["parser"]
    cells = defaultdict(list)
    for line in args.corpus.open():
        r = json.loads(line)
        cells[(r["model"], r["register"])].append(r)
    jobs = [(k, v, str(args.outdir), pcfg, args.templates) for k, v in sorted(cells.items())]
    t0 = time.time()
    results = {}
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        for (cell, rows, fails) in ex.map(do_cell, jobs):
            results[cell] = (rows, fails)
            ok = sum(1 for r in rows if r["candidates"]
                     and r["candidates"][0]["sem_status"] == "success")
            print(f"cell {cell[0]} x {cell[1]}: {len(rows)} sentences, "
                  f"{ok} lifted, {len(fails)} missing from cache; "
                  f"{(time.time() - t0) / 60:.1f} min", flush=True)
    n = lifted = 0
    with args.out.open("w") as f:
        for cell in sorted(results):
            for r in results[cell][0]:
                f.write(json.dumps(r) + "\n")
                n += 1
                lifted += bool(r["candidates"]) and r["candidates"][0]["sem_status"] == "success"
    print(f"RESEMANTIZED: {n} sentences, lift rate {lifted / n:.3f}, "
          f"{(time.time() - t0) / 60:.1f} min -> {args.out}")


if __name__ == "__main__":
    main()
