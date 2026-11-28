"""Keep only the records of parsed.jsonl whose sent_id is in a subsample
file (so H1/H2 run on exactly the same parses as H3, no re-parsing)."""
import argparse, json
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--parsed", type=Path, default=Path("data/parsed.jsonl"))
ap.add_argument("--subsample", type=Path, default=Path("data/subsample.jsonl"))
ap.add_argument("--out", type=Path, default=Path("data/parsed_sub.jsonl"))
a = ap.parse_args()
ids = {json.loads(l)["sent_id"] for l in a.subsample.open()}
n = 0
with a.out.open("w") as f:
    for line in a.parsed.open():
        if json.loads(line)["sent_id"] in ids:
            f.write(line); n += 1
print(f"subsample: {len(ids)} ids, {n} parsed records kept -> {a.out}")
