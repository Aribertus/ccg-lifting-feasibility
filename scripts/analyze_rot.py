"""Summaries of the rotation experiment (H1 and incremental H2) overall and
by register and by generating model. Usage: analyze_rot.py <out.jsonl>"""
import json
import sys
from collections import Counter, defaultdict

rows = [json.loads(l) for l in open(sys.argv[1])]


def summarize(sub):
    n = len(sub)
    both = [r for r in sub if r["lift_orig"] and r["lift_rot"]]
    rotated = [r for r in both if r["rotated"] > 0]
    h1 = Counter(r["h1"] for r in rotated)
    P = [p for r in both for p in r.get("preds", [])]
    rel = [p for p in P if p["arity"] >= 2]
    prop = [p for p in P if p["arity"] == 1]

    def frac(xs, key):
        return round(sum(p[key] > 0 for p in xs) / len(xs), 3) if xs else None

    def mean(xs, key):
        return round(sum(p[key] for p in xs) / len(xs), 3) if xs else None

    return {
        "sentences": n,
        "rotated_sentences": sum(r["rotated"] > 0 for r in sub),
        "rotations": sum(r["rotated"] for r in sub),
        "type_raisings": sum(r["raised"] for r in sub),
        "category_errors": sum(len(r["cat_errors"]) for r in sub),
        "lift_normal_form": round(sum(r["lift_orig"] for r in sub) / n, 3),
        "lift_rotated": round(sum(r["lift_rot"] for r in sub) / n, 3),
        "H1_rotated_and_lifted": len(rotated),
        "H1_levels": dict(h1),
        "H1_invariance": round(h1["STRICT"] / len(rotated), 4) if rotated else None,
        "connectedness_normal_form": round(sum(r["conn_orig"] for r in sub) / n, 3),
        "connectedness_rotated": round(sum(r["conn_rot"] for r in sub) / n, 3),
        "relations_n": len(rel),
        "relations_frac_before_end_nf": frac(rel, "lead_orig"),
        "relations_frac_before_end_rot": frac(rel, "lead_rot"),
        "relations_mean_lead_nf": mean(rel, "lead_orig"),
        "relations_mean_lead_rot": mean(rel, "lead_rot"),
        "properties_n": len(prop),
        "properties_frac_before_end_nf": frac(prop, "lead_orig"),
        "properties_frac_before_end_rot": frac(prop, "lead_rot"),
        "relations_earlier_with_rotation": round(
            sum(p["lead_rot"] > p["lead_orig"] for p in rel) / len(rel), 3) if rel else None,
        "relations_later_with_rotation": round(
            sum(p["lead_rot"] < p["lead_orig"] for p in rel) / len(rel), 3) if rel else None,
    }


out = {"overall": summarize(rows)}
for key in ("register", "model"):
    groups = defaultdict(list)
    for r in rows:
        groups[r[key]].append(r)
    out[f"by_{key}"] = {g: summarize(v) for g, v in sorted(groups.items())}
out["non_strict_examples"] = [
    {"sent_id": r["sent_id"], "h1": r["h1"], "sentence": r["sentence"][:160]}
    for r in rows if r.get("h1") not in (None, "STRICT")][:20]
print(json.dumps(out, indent=1))
