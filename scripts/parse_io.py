"""Reader for depccg's jigg_xml_ccg2lambda output (one call, n-best trees
AND their ccg2lambda semantics), pinned to depccg v3's printer:

  <sentence>
    <tokens><token id="sN_i" surf=".." base=".." .../>...</tokens>
    <ccg id="sN_ccgK" root="sN_spM" score="..">          # one per candidate
       <span id category begin end (terminal|child rule)/>...
    <semantics status=".." ccg_id="sN_ccgK" root="sN_spM">  # one per candidate
       <span id (child) sem type/>...                     # partial sems kept

Per-candidate supertags are read from each <ccg>'s terminal spans (NOT from
<tokens>, whose cat attribute reflects the 1-best only). Semantics spans
carry only id/child/sem/type; begin/end are recovered by joining span ids
against the matching <ccg> element.

NOTE on input hygiene: depccg 3.0 ships a stray debugging `print(SENTENCES)`
in depccg/semantics/ccg2lambda/parse.py which emits a Python repr of the
sentence list to stdout BEFORE the serialized XML. read_sentences therefore
discards everything preceding the first XML declaration (or first tag at
the start of a line) instead of assuming the stream starts clean.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict

from lxml import etree


def _trim_leading_junk(xml_bytes: bytes) -> bytes:
    """Drop any non-XML prefix (e.g. depccg 3.0's stray repr print)."""
    idx = xml_bytes.find(b"<?xml")
    if idx == -1:
        # no declaration: fall back to the first tag at a line start
        for probe in (b"<root", b"<document", b"<sentences"):
            idx = xml_bytes.find(probe)
            if idx != -1:
                break
    if idx > 0:
        return xml_bytes[idx:]
    return xml_bytes


@dataclass
class Candidate:
    ccg_id: str
    score: float | None
    root_cat: str
    supertags: list[str]
    sem_status: str | None = None  # success | failed | None (no semantics run)
    formula: str | None = None
    # span-level partial semantics joined with ccg span extents:
    # list of (begin, end, sem_string), sorted by (end, begin)
    sem_spans: list[tuple[int, int, str]] = field(default_factory=list)


@dataclass
class ParsedSentence:
    tokens: list[str]
    candidates: list[Candidate]

    @property
    def n_tokens(self) -> int:
        return len(self.tokens)


def read_sentences(xml_bytes: bytes) -> list[ParsedSentence]:
    root = etree.fromstring(_trim_leading_junk(xml_bytes))
    out: list[ParsedSentence] = []
    for sent in root.findall(".//sentence"):
        tokens = [t.get("surf", t.get("word", ""))
                  for t in sent.findall("./tokens/token")]
        ccgs: dict[str, Candidate] = {}
        span_extent: dict[str, dict[str, tuple[int, int]]] = {}
        for ccg in sent.findall("./ccg"):
            spans = ccg.findall("./span")
            extent = {s.get("id"): (int(s.get("begin")), int(s.get("end")))
                      for s in spans}
            span_extent[ccg.get("id")] = extent
            terminals = sorted(
                (s for s in spans if s.get("terminal") is not None),
                key=lambda s: int(s.get("begin")),
            )
            root_id = ccg.get("root")
            root_cat = next(
                s.get("category") for s in spans if s.get("id") == root_id)
            score = ccg.get("score")
            ccgs[ccg.get("id")] = Candidate(
                ccg_id=ccg.get("id"),
                score=float(score) if score is not None else None,
                root_cat=root_cat,
                supertags=[s.get("category") for s in terminals],
            )
        for sem in sent.findall("./semantics"):
            cand = ccgs.get(sem.get("ccg_id"))
            if cand is None:
                continue
            cand.sem_status = sem.get("status")
            if cand.sem_status != "success":
                continue
            extent = span_extent[sem.get("ccg_id")]
            root_id = sem.get("root")
            pieces = []
            for s in sem.findall("./span"):
                formula = s.get("sem")
                if formula is None or s.get("id") not in extent:
                    continue
                b, e = extent[s.get("id")]
                pieces.append((b, e, formula))
                if s.get("id") == root_id:
                    cand.formula = formula
            cand.sem_spans = sorted(pieces, key=lambda p: (p[1], p[0]))
        out.append(ParsedSentence(tokens=tokens,
                                  candidates=list(ccgs.values())))
    return out


def to_jsonl(parsed: list[ParsedSentence], sent_ids: list[str], fh) -> None:
    for sid, ps in zip(sent_ids, parsed):
        rec = {"sent_id": sid, "tokens": ps.tokens,
               "candidates": [asdict(c) for c in ps.candidates]}
        fh.write(json.dumps(rec) + "\n")
