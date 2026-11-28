"""Synthetic recovery test for the H3 analysis: inject a known register
effect (coverage falls R1 -> R5) with NO model effect, and check both
estimators recover the pattern. This validates the analysis code, not
the hypothesis."""
import sys, pathlib, json

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from metrics_h3 import fit_mixed, fit_sensitivity, rates_table  # noqa: E402


def synthetic(seed=7, n_per_cell=80):
    rng = np.random.default_rng(seed)
    regs = ["R1", "R2", "R3", "R4", "R5"]
    base = {"R1": 2.2, "R2": 1.8, "R3": 1.4, "R4": 0.8, "R5": 0.0}  # logits
    rows = []
    topics = [f"t{i:02d}" for i in range(25)]
    topic_re = {t: rng.normal(0, 0.3) for t in topics}
    for model in ["M1", "M2", "M3", "M4"]:
        for reg in regs:
            for i in range(n_per_cell):
                topic = topics[i % 25]
                n_tok = int(rng.integers(5, 41))
                logit = base[reg] + topic_re[topic] - 0.02 * (n_tok - 20)
                p = 1 / (1 + np.exp(-logit))
                rows.append(dict(
                    sent_id=f"{model}:{reg}:{i}", model=model, register=reg,
                    topic=topic, gen_id=f"{model}:{reg}:{i // 12}",
                    n_tokens=n_tok, parse_ok=1,
                    lift_ok=int(rng.random() < p)))
    df = pd.DataFrame(rows)
    df["z_len"] = (df.n_tokens - df.n_tokens.mean()) / df.n_tokens.std()
    return df


def test_h3_recovers_register_not_model():
    df = synthetic()
    tab = rates_table(df)
    # monotone decline across registers in the raw rates
    means = df.groupby("register")["lift_ok"].mean()
    assert means["R1"] > means["R3"] > means["R5"]

    sens = fit_sensitivity(df, "lift_ok")
    params = sens.params
    reg_effects = [v for k, v in params.items() if k.startswith("C(register)")]
    mod_effects = [v for k, v in params.items() if k.startswith("C(model)")]
    # register effects large and negative (R1 is the reference level);
    # model effects near zero
    assert min(abs(v) for v in reg_effects[-2:]) > 0.8
    assert max(abs(v) for v in mod_effects) < 0.4

    vb = fit_mixed(df, "lift_ok")
    names = list(vb.model.exog_names)
    fe = dict(zip(names, vb.fe_mean))
    reg_fe = [v for k, v in fe.items() if k.startswith("C(register)")]
    mod_fe = [v for k, v in fe.items() if k.startswith("C(model)")]
    assert min(abs(v) for v in reg_fe[-2:]) > 0.6
    assert max(abs(v) for v in mod_fe) < 0.4
