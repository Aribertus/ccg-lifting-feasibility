"""Draw the seeded, stratified subsamples (protocol: H1/H2 n=500,
validation n=100) from the frozen corpus. Stratification: equal shares
per (model x register) cell; seeded, so the draw is reproducible and
made ONCE, before any parsing of the subsample."""
from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

import yaml


def draw(corpus: Path, n: int, seed: int, exclude: set[str] = frozenset()):
    cells = defaultdict(list)
    for line in corpus.open():
        rec = json.loads(line)
        if rec["sent_id"] in exclude:
            continue
        cells[(rec["model"], rec["register"])].append(rec)
    rng = random.Random(seed)
    per_cell = max(1, n // len(cells))
    out = []
    for key in sorted(cells):
        pool = cells[key]
        rng.shuffle(pool)
        out.extend(pool[:per_cell])
    return out[:n]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=Path("config.yaml"))
    ap.add_argument("--corpus", type=Path, default=Path("data/corpus.jsonl"))
    args = ap.parse_args()
    cfg = yaml.safe_load(args.config.read_text())

    sub = draw(args.corpus, cfg["h1_h2_subsample"], cfg["seed"])
    with open("data/subsample.jsonl", "w") as f:
        for r in sub:
            f.write(json.dumps(r) + "\n")
    val = draw(args.corpus, cfg["validation_sample"], cfg["seed"] + 1,
               exclude={r["sent_id"] for r in sub})
    with open("data/validation_sample.jsonl", "w") as f:
        for r in val:
            f.write(json.dumps(r) + "\n")
    print(f"subsample: {len(sub)}; validation: {len(val)}")


if __name__ == "__main__":
    main()
