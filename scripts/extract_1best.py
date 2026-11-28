"""Extract the 1-best parse tree of every corpus sentence from the parse
cache (data/parses/<cell>/), dropping n-best candidates and semantics.
Walks the cache exactly as run_parse.py built it (20-sentence chunks,
recursive halves on failure, __nb1 fallbacks).
Output: data/onebest/<cell>.xml, one <sentence sent_id=...> per sentence.
"""
import json
from collections import defaultdict
from pathlib import Path

from lxml import etree

from parse_io import _trim_leading_junk

cache = Path("data/parses")
out_dir = Path("data/onebest")
out_dir.mkdir(parents=True, exist_ok=True)


def load(path, n):
    if not path.exists():
        return None
    root = etree.fromstring(_trim_leading_junk(path.read_bytes()))
    sents = list(root.iter("sentence"))
    return sents if len(sents) == n else None


def collect(sents, cell_dir):
    key = f"{sents[0]['sent_id']}__{sents[-1]['sent_id']}".replace(":", "-")
    got = load(cell_dir / f"{key}.xml", len(sents))
    if got is not None:
        return list(zip(sents, got))
    if len(sents) > 1:
        mid = len(sents) // 2
        return collect(sents[:mid], cell_dir) + collect(sents[mid:], cell_dir)
    got = load(cell_dir / f"{key}__nb1.xml", 1)
    return list(zip(sents, got)) if got is not None else []


cells = defaultdict(list)
for line in open("data/corpus.jsonl"):
    r = json.loads(line)
    cells[(r["model"], r["register"])].append(r)

total = 0
for (model, reg), sents in sorted(cells.items()):
    doc = etree.Element("root")
    holder = etree.SubElement(etree.SubElement(doc, "document"), "sentences")
    pairs = []
    for i in range(0, len(sents), 20):
        pairs += collect(sents[i:i + 20], cache / f"{model}_{reg}")
    for rec, s in pairs:
        new = etree.SubElement(holder, "sentence")
        new.set("sent_id", rec["sent_id"])
        new.append(s.find("tokens"))
        new.append(s.find("ccg"))
    (out_dir / f"{model}_{reg}.xml").write_bytes(etree.tostring(doc))
    total += len(pairs)
    print(f"{model} x {reg}: {len(pairs)} of {len(sents)} sentences")
print(f"EXTRACTED {total} sentences -> {out_dir}/")
