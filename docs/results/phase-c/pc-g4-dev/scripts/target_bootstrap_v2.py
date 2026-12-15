"""PC-G4 development: corrected target bootstrap, from the archived selection outputs only.

Reads sel_d500/wells_*.jsonl.gz (run once from de48de5); no engine is run, nothing retuned.
Paired well bootstrap, 4,000 resamples, seed 20261216 (as the original boot.py).

Definitions (PHDE, per assessment s of a well):
- available: the arm produced a forecast at s (``available`` true).
- finite: the arm's 80 % interval has q90 <= 365 (``interval.open`` false); open otherwise.
- scored: outcome observed (``score`` in {"covered", "miss"}).
- marginal finite coverage of an arm = covered / scored finite intervals of that arm (the
  definition used in the analysis summary and in the report's section 3.2).
- joint availability = assessments available in both arms.
- joint-finite coverage contrast = on assessments available in both arms whose intervals are
  finite and scored in both arms: candidate covered share minus baseline covered share.
- transitions = joint assessments finite in one arm and open in the other.
"""

import json
import sys
from pathlib import Path

import numpy as np

from pumpguard.phasec.analysis import well_metrics
from pumpguard.phasec.evaluation import load_archive

SEL = Path(sys.argv[1])
rng = np.random.default_rng(20261216)
B = 4000


def boot(num_a, den_a, num_b, den_b):
    n = len(num_a)
    idx = rng.integers(0, n, size=(B, n))

    def f(num, den):
        return num[idx].sum(1) / den[idx].sum(1)

    d = f(num_a, den_a) - f(num_b, den_b)
    pt = num_a.sum() / den_a.sum() - num_b.sum() / den_b.sum()
    q = {f"q{p:g}".replace(".", ""): float(np.quantile(d, p)) for p in (0.025, 0.05, 0.95, 0.975)}
    return {"point": float(pt), **q}


def finite_scored(x):
    return (
        bool(x.get("available"))
        and "interval" in x
        and not x["interval"]["open"]
        and (x.get("score") in ("covered", "miss"))
    )


recs = load_archive(SEL, ["P2", "B2"])
out = {"source": str(SEL), "resamples": B, "seed": 20261216}
P = [r for r in recs["P2"] if r["status"] == "valid"]
a = np.array([well_metrics(r, "A-def+CAND-2")["phde"]["mae_wref"] for r in P]) * 100
b = np.array([well_metrics(r, "A-def")["phde"]["mae_wref"] for r in P]) * 100
one = np.ones(len(P))
out["CAND-2 P2 mae_wref pp (well mean)"] = boot(a, one, b, one) | {"wells": len(P)}

W = [r for r in recs["B2"] if r["status"] == "valid"]
for cand in ("CAND-5", "CAND-3"):
    m = {k: [] for k in ("ha", "na", "hb", "nb", "jh_a", "jh_b", "jn")}
    tr = {
        "finite_both": 0,
        "open_both": 0,
        "finite_to_open": 0,
        "open_to_finite": 0,
        "unscored_or_unavailable": 0,
        "cand_missing_base_available": 0,
    }
    for r in W:
        A = well_metrics(r, f"A-def+{cand}")["phde"]["assessments"]
        Bs = well_metrics(r, "A-def")["phde"]["assessments"]
        assert [x["day"] for x in A] == [x["day"] for x in Bs]
        fa = [x for x in A if finite_scored(x)]
        fb = [x for x in Bs if finite_scored(x)]
        m["ha"].append(sum(x["score"] == "covered" for x in fa))
        m["na"].append(len(fa))
        m["hb"].append(sum(x["score"] == "covered" for x in fb))
        m["nb"].append(len(fb))
        jh_a = jh_b = jn = 0
        for xa, xb in zip(A, Bs, strict=True):
            if xb.get("available") and not xa.get("available"):
                tr["cand_missing_base_available"] += 1
            if (
                not (xa.get("available") and xb.get("available"))
                or "interval" not in xa
                or ("interval" not in xb)
            ):
                tr["unscored_or_unavailable"] += 1
                continue
            oa, ob = xa["interval"]["open"], xb["interval"]["open"]
            key = (
                ("open_both" if oa else "open_to_finite")
                if ob
                else ("finite_to_open" if oa else "finite_both")
            )
            tr[key] += 1
            if finite_scored(xa) and finite_scored(xb):
                jn += 1
                jh_a += xa["score"] == "covered"
                jh_b += xb["score"] == "covered"
        m["jh_a"].append(jh_a)
        m["jh_b"].append(jh_b)
        m["jn"].append(jn)
    v = {k: np.array(x, float) for k, x in m.items()}
    out[f"{cand} B2 finite coverage, marginal (report definition)"] = boot(
        v["ha"], v["na"], v["hb"], v["nb"]
    ) | {
        "scored_finite": [int(v["na"].sum()), int(v["nb"].sum())],
        "covered": [int(v["ha"].sum()), int(v["hb"].sum())],
    }
    out[f"{cand} B2 finite coverage, joint finite in both arms"] = boot(
        v["jh_a"], v["jn"], v["jh_b"], v["jn"]
    ) | {
        "joint_scored_finite": int(v["jn"].sum()),
        "covered": [int(v["jh_a"].sum()), int(v["jh_b"].sum())],
    }
    out[f"{cand} B2 interval transitions (candidate vs baseline)"] = tr
print(json.dumps(out, indent=1))
Path(sys.argv[2]).write_text(json.dumps(out, indent=1) + "\n")
