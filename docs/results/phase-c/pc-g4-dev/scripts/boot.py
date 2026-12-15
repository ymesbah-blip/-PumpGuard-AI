"""Dev-only paired well bootstrap of the two target contrasts (selection block)."""

import json
import pathlib

import numpy as np

from pumpguard.phasec.analysis import well_metrics
from pumpguard.phasec.evaluation import load_archive

recs = load_archive(pathlib.Path("sel_d500"), ["P2", "B2"])
rng = np.random.default_rng(20261216)
B = 4000


def boot(num_a, den_a, num_b, den_b, ratio=True):
    n = len(num_a)
    idx = rng.integers(0, n, size=(B, n))

    def f(num, den):
        return num[idx].sum(1) / den[idx].sum(1)

    d = f(num_a, den_a) - f(num_b, den_b)
    pt = num_a.sum() / den_a.sum() - num_b.sum() / den_b.sum()
    return {
        "point": pt,
        "q0025": float(np.quantile(d, 0.025)),
        "q0975": float(np.quantile(d, 0.975)),
        "q05": float(np.quantile(d, 0.05)),
        "q95": float(np.quantile(d, 0.95)),
    }


out = {}
# CAND-2: P2 wear MAE vs w_ref (well mean of daily |err|, mean over wells)
P = [r for r in recs["P2"] if r["status"] == "valid"]
a = np.array([well_metrics(r, "A-def+CAND-2")["phde"]["mae_wref"] for r in P]) * 100
b = np.array([well_metrics(r, "A-def")["phde"]["mae_wref"] for r in P]) * 100
one = np.ones(len(P))
out["CAND-2 P2 mae_wref pp"] = boot(a, one, b, one)
# CAND-5 and CAND-3: B2 finite coverage, jointly available finite assessments
Bw = [r for r in recs["B2"] if r["status"] == "valid"]
for cand in ("CAND-5", "CAND-3"):
    ha, na, hb, nb = [], [], [], []
    for r in Bw:
        A = well_metrics(r, f"A-def+{cand}")["phde"]["assessments"]
        Bb = well_metrics(r, "A-def")["phde"]["assessments"]
        fa = [
            x
            for x in A
            if x.get("available")
            and "interval" in x
            and not x["interval"]["open"]
            and x.get("score") in ("covered", "miss")
        ]
        fb = [
            x
            for x in Bb
            if x.get("available")
            and "interval" in x
            and not x["interval"]["open"]
            and x.get("score") in ("covered", "miss")
        ]
        ha.append(sum(x["score"] == "covered" for x in fa))
        na.append(len(fa))
        hb.append(sum(x["score"] == "covered" for x in fb))
        nb.append(len(fb))
    out[f"{cand} B2 finite coverage"] = boot(
        np.array(ha, float), np.array(na, float), np.array(hb, float), np.array(nb, float)
    )
    out[f"{cand} B2 finite coverage"]["n_assess"] = [int(sum(na)), int(sum(nb))]
print(json.dumps(out, indent=1))
pathlib.Path("sel_d500/target_bootstrap.json").write_text(json.dumps(out, indent=1))
