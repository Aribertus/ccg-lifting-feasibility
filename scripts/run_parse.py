"""Step 03: drive depccg over the frozen corpus and normalize its output.

Robustness design (2026-11-22, after two full-corpus stalls):

1. depccg 3.0 parses batches of more than 20 sentences by forking a
   multiprocessing.Pool after PyTorch is loaded; the workers can deadlock
   and depccg polls forever at ~0% CPU. Batches of <= 20 run in-process.
   -> every depccg call gets at most 20 sentences.

2. n-best search explosion. With --nbest 25, sentences rich in coordination
   and comma lists ("parks, street trees, balconies and gardens") make the
   A* search run for many minutes at 100% CPU while it enumerates 25
   near-equivalent groupings; the 1-best parse of the same sentence is fast.
   -> fallback ladder, applied per sentence:
        a. 25-best parse + semantics under a time budget scaled to chunk size;
        b. on timeout/failure, the chunk is halved recursively down to single
           sentences (each level with its own scaled budget);
        c. a single sentence that still fails at 25-best is retried at
           1-best: it counts for coverage (H3) and availability (H2) and is
           excluded from H1 (which needs alternative derivations); its
           record carries "nbest_used": 1;
        d. only if 1-best also fails is it a lift failure, logged with both
           reasons in <out>_failures.jsonl and absent from parsed.jsonl
           (metrics_h3 counts absence as lift failure).
   Each call runs in its own process group; on timeout the whole group is
   killed.

Finished calls are cached under <outdir>/<cell>/ (<key>.xml), and failed
calls as <key>.fail, so reruns resume without repeating timeouts. To retry
failures (e.g. with a larger budget), delete the .fail files.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import time
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path

import yaml

from parse_io import read_sentences

DEPCCG_INPROCESS_MAX = 20  # depccg.parsing max_chunk_size


def log(msg: str) -> None:
    print(msg, flush=True)


def depccg_cmd(pcfg: dict) -> list[str]:
    """Base depccg_en invocation. An empty/absent 'model' means the default
    English model installed by `depccg_en download` (no --model flag)."""
    cmd = ["depccg_en"]
    if pcfg.get("model"):
        cmd += ["--model", pcfg["model"]]
    cmd += ["--annotator", pcfg["annotator"]]
    return cmd


def call_depccg(cmd: list[str], text: str, timeout: float):
    """Run depccg in its own process group; kill the whole group on timeout.
    Returns (stdout, '') on success or (None, reason) on failure."""
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, start_new_session=True)
    try:
        out, err = proc.communicate(text.encode(), timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.communicate()
        return None, f"timeout>{timeout:.0f}s"
    if proc.returncode != 0:
        tail = err.decode(errors="replace").strip().splitlines()[-1:] or ["?"]
        return None, f"exit {proc.returncode}: {tail[0][:200]}"
    return out, ""


class Parser:
    def __init__(self, base_cmd: list[str], pcfg: dict, templates: str,
                 t_base: float, t_per: float, t_single_1best: float):
        tail = ["--format", "jigg_xml_ccg2lambda",
                "--semantic-templates", templates,
                "--root-cats", pcfg["root_cats_full"], "--tokenize"]
        self.cmd_n = base_cmd + ["--nbest", str(pcfg["nbest"])] + tail
        self.cmd_1 = base_cmd + ["--nbest", "1"] + tail
        self.nbest = int(pcfg["nbest"])
        self.t_base, self.t_per = t_base, t_per
        self.t_single_1best = t_single_1best
        self.failures: list[dict] = []
        self.reduced: list[str] = []

    def _try(self, sents, cmd, timeout, xml_path):
        """One cached depccg call. Returns (parsed list | None, reason, secs).
        Failures are cached too (<key>.fail), so a rerun does not sit
        through the same timeouts again."""
        fail_path = xml_path.with_suffix(".fail")
        if fail_path.exists():
            return None, fail_path.read_text().strip() + " (cached)", 0.0
        if xml_path.exists():
            try:
                parsed = read_sentences(xml_path.read_bytes())
                if len(parsed) == len(sents):
                    return parsed, "", 0.0
            except Exception:
                pass
        text = "\n".join(s["sentence"] for s in sents) + "\n"
        t0 = time.time()
        out, reason = call_depccg(cmd, text, timeout)
        dt = time.time() - t0
        if out is not None:
            try:
                parsed = read_sentences(out)
            except Exception as exc:
                parsed, reason = None, f"unreadable output: {exc}"[:200]
            else:
                if len(parsed) != len(sents):
                    parsed, reason = None, f"returned {len(parsed)} of {len(sents)}"
        else:
            parsed = None
        if parsed is None:
            fail_path.write_text(reason)
            return None, reason, dt
        xml_path.write_bytes(out)
        return parsed, "", dt

    def parse(self, sents: list[dict], cache_dir: Path, depth: int = 0):
        """Returns [(sent_id, ParsedSentence, nbest_used)]."""
        ind = "    " * (depth + 1)
        key = f"{sents[0]['sent_id']}__{sents[-1]['sent_id']}".replace(":", "-")
        timeout = self.t_base + self.t_per * len(sents)
        parsed, reason, dt = self._try(sents, self.cmd_n, timeout,
                                       cache_dir / f"{key}.xml")
        if parsed is not None:
            if dt:
                log(f"{ind}ok  {len(sents):3d} sentences in {dt:6.1f}s "
                    f"({dt / len(sents):.2f}s/sent)")
            return [(s["sent_id"], p, self.nbest) for s, p in zip(sents, parsed)]

        if len(sents) > 1:
            log(f"{ind}split {len(sents)} sentences ({reason})")
            mid = len(sents) // 2
            return (self.parse(sents[:mid], cache_dir, depth + 1)
                    + self.parse(sents[mid:], cache_dir, depth + 1))

        sid = sents[0]["sent_id"]
        parsed1, reason1, dt1 = self._try(sents, self.cmd_1, self.t_single_1best,
                                          cache_dir / f"{key}__nb1.xml")
        if parsed1 is not None:
            log(f"{ind}1-best fallback {sid} ok ({reason} at {self.nbest}-best)")
            self.reduced.append(sid)
            return [(sid, parsed1[0], 1)]
        log(f"{ind}FAIL {sid}: {reason}; 1-best: {reason1}")
        self.failures.append({"sent_id": sid,
                              "reason_nbest": reason, "reason_1best": reason1,
                              "n_tokens": sents[0].get("n_tokens"),
                              "sentence": sents[0]["sentence"]})
        return []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=Path("config.yaml"))
    ap.add_argument("--corpus", type=Path, default=Path("data/corpus.jsonl"))
    ap.add_argument("--outdir", type=Path, default=Path("data/parses"))
    ap.add_argument("--out", type=Path, default=Path("data/parsed.jsonl"))
    ap.add_argument("--templates", type=str, default=None,
                    help="override parser.templates (sensitivity run)")
    ap.add_argument("--chunk", type=int, default=DEPCCG_INPROCESS_MAX,
                    help="sentences per depccg call (capped at 20)")
    ap.add_argument("--t-base", type=float, default=40,
                    help="seconds allowed per call, fixed part (model load)")
    ap.add_argument("--t-per", type=float, default=5,
                    help="seconds allowed per call, per sentence")
    ap.add_argument("--t-single-1best", type=float, default=90,
                    help="seconds allowed for the 1-best retry of one sentence")
    args = ap.parse_args()
    args.chunk = max(1, min(args.chunk, DEPCCG_INPROCESS_MAX))
    cfg = yaml.safe_load(args.config.read_text())
    pcfg = cfg["parser"]
    fail_path = args.out.with_name(args.out.stem + "_failures.jsonl")

    parser = Parser(depccg_cmd(pcfg), pcfg, args.templates or pcfg["templates"],
                    args.t_base, args.t_per, args.t_single_1best)

    cells: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for line in args.corpus.open():
        rec = json.loads(line)
        cells[(rec["model"], rec["register"])].append(rec)

    n_ok = 0
    used = Counter()
    t_start = time.time()
    with args.out.open("w") as fout:
        for ci, ((model, reg), sents) in enumerate(sorted(cells.items()), 1):
            cache_dir = args.outdir / f"{model}_{reg}"
            cache_dir.mkdir(parents=True, exist_ok=True)
            log(f"cell {ci}/{len(cells)}  {model} x {reg}: {len(sents)} sentences")
            for i in range(0, len(sents), args.chunk):
                for sid, ps, nb in parser.parse(sents[i:i + args.chunk], cache_dir):
                    fout.write(json.dumps({
                        "sent_id": sid, "tokens": ps.tokens, "nbest_used": nb,
                        "candidates": [asdict(c) for c in ps.candidates],
                    }) + "\n")
                    n_ok += 1
                    used[nb] += 1
                fout.flush()
            log(f"  cell done; {(time.time() - t_start) / 60:.1f} min elapsed")

    with fail_path.open("w") as ff:
        for f in parser.failures:
            ff.write(json.dumps(f) + "\n")
    log(f"PARSE DONE: {n_ok} parsed ({used[parser.nbest]} at {parser.nbest}-best, "
        f"{used[1] if parser.nbest != 1 else 0} reduced to 1-best), "
        f"{len(parser.failures)} lift failures -> {fail_path}; "
        f"{(time.time() - t_start) / 60:.1f} min total")


if __name__ == "__main__":
    main()
