"""H3 — coverage tracks register, not model (D5: mixed-effects).

Per sentence, two nested outcomes:
  parse_ok : the parser returned at least one candidate
  lift_ok  : the top candidate's semantics succeeded AND its formula
             parses under lambda_norm.normalize (end-to-end lift)

Primary model (pre-registered): Bayesian binomial mixed GLM
  lift_ok ~ C(register) + C(model) + z(n_tokens)  + (1 | topic)
via statsmodels BinomialBayesMixedGLM (variational fit).

Sensitivity: plain GLM with topic fixed effects and cluster-robust
standard errors clustered on gen_id.

Success criterion (pre-registered): register coefficients substantial and
monotone in the frozen R1..R5 ordering; model coefficients negligible.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from statsmodels.genmod.bayes_mixed_glm import BinomialBayesMixedGLM

from lambda_norm import normalize


def build_frame(corpus_path: Path, parsed_path: Path) -> pd.DataFrame:
    meta = {json.loads(l)["sent_id"]: json.loads(l)
            for l in corpus_path.open()}
    rows = []
    seen = set()
    for line in parsed_path.open():
        rec = json.loads(line)
        m = meta.get(rec["sent_id"])
        if m is None:
            continue
        seen.add(rec["sent_id"])
        cands = rec["candidates"]
        parse_ok = len(cands) > 0
        lift_ok = False
        if parse_ok:
            top = cands[0]
            if top.get("sem_status") == "success" and top.get("formula"):
                try:
                    normalize(top["formula"])
                    lift_ok = True
                except Exception:
                    lift_ok = False
        rows.append(dict(sent_id=rec["sent_id"], model=m["model"],
                         register=m["register"], topic=m["topic"],
                         gen_id=m["gen_id"], n_tokens=m["n_tokens"],
                         parse_ok=int(parse_ok), lift_ok=int(lift_ok)))
    # sentences missing from parsed output are hard parser failures
    for sid, m in meta.items():
        if sid not in seen:
            rows.append(dict(sent_id=sid, model=m["model"],
                             register=m["register"], topic=m["topic"],
                             gen_id=m["gen_id"], n_tokens=m["n_tokens"],
                             parse_ok=0, lift_ok=0))
    df = pd.DataFrame(rows)
    df["z_len"] = (df.n_tokens - df.n_tokens.mean()) / df.n_tokens.std()
    return df


def fit_mixed(df: pd.DataFrame, outcome: str):
    model = BinomialBayesMixedGLM.from_formula(
        f"{outcome} ~ C(register) + C(model) + z_len",
        {"topic": "0 + C(topic)"},
        df,
    )
    return model.fit_vb()


def fit_sensitivity(df: pd.DataFrame, outcome: str):
    m = smf.glm(
        f"{outcome} ~ C(register) + C(model) + z_len + C(topic)",
        data=df, family=sm.families.Binomial(),
    )
    return m.fit(cov_type="cluster", cov_kwds={"groups": df["gen_id"]})


def rates_table(df: pd.DataFrame) -> pd.DataFrame:
    return (df.groupby(["register", "model"])[["parse_ok", "lift_ok"]]
              .mean().round(3))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", type=Path, default=Path("data/corpus.jsonl"))
    ap.add_argument("--parsed", type=Path, default=Path("data/parsed.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("data/h3_frame.csv"))
    args = ap.parse_args()

    df = build_frame(args.corpus, args.parsed)
    df.to_csv(args.out, index=False)
    print(rates_table(df).to_string())
    print("\n== mixed-effects (lift_ok), variational Bayes ==")
    res = fit_mixed(df, "lift_ok")
    print(res.summary())
    print("\n== sensitivity: GLM + topic FE + cluster-robust SE ==")
    print(fit_sensitivity(df, "lift_ok").summary())


if __name__ == "__main__":
    main()
