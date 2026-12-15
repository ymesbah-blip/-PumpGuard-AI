"""Dev-only selection table (registration 10.2): R0 guard point estimates and targets."""

import json
import sys
from pathlib import Path

a = json.loads(Path(sys.argv[1]).read_text())["descriptive"]
cands = [f"A-def+CAND-{k}" for k in range(1, 6)]


def pt(x):
    return x.get("point", x.get("mean")) if isinstance(x, dict) else x


def m(cell, arm):
    c = a[cell][arm]["phde"]
    r = c["rul"]
    br = r["brier"].get("365")
    br = br["decomposition"]["brier"] if br else None
    cf, co = r["coverage_finite"], r["coverage_open"]
    nf, no = cf.get("n") or 0, co.get("n") or 0
    av = c["availability"]
    return {
        "mae": c["mae_wref"]["point"] * 100,
        "fa": c["false_alert"]["rate"],
        "brier": br,
        "lq": abs(r["lower_quantile"]["exceedance"] - 0.10),
        "lqm": abs(r["lower_quantile"]["exceedance"] - r["lower_quantile"]["mean_m10"]),
        "lqx": r["lower_quantile"]["exceedance"],
        "flag": c["sensor_flag"]["rate"],
        "avail": av["available"] / av["eligible"],
        "cf": cf.get("coverage"),
        "co": co.get("coverage"),
        "width": pt(r["finite_width_mean"]),
        "open": no / (nf + no) if nf + no else None,
        "IS": pt(r["interval_score_finite_observed"]),
    }


G = [
    ("mae", "le", 0.10),
    ("fa", "le", 0.03),
    ("brier", "le", 0.01),
    ("lq", "le", 0.03),
    ("lqm", "le", 0.03),
    ("flag", "le", 0.03),
    ("avail", "ge", -0.01),
    ("cf", "ge", -0.03),
    ("co", "ge", -0.03),
    ("width%", "le", 10.0),
    ("open", "le", 0.05),
    ("IS%", "le", 5.0),
]
b = m("R0", "A-def")
print("R0 baseline:", {k: (round(v, 4) if isinstance(v, float) else v) for k, v in b.items()})
out = {}
for arm in cands:
    c = m("R0", arm)
    row = {}
    fails = []
    for g, d, mar in G:
        if g.endswith("%"):
            k = g[:-1]
            diff = 100 * (c[k] / b[k] - 1)
        else:
            diff = c[g] - b[g]
        ok = diff <= mar + 1e-12 if d == "le" else diff >= mar - 1e-12
        row[g] = round(diff, 4)
        if not ok:
            fails.append(g)
    over = c["cf"] > 0.90
    if over:
        fails.append("over-coverage(abs cf>0.90)")
    out[arm] = {"diff": row, "abs_cf": round(c["cf"], 3), "fails": fails}
    print(arm, row, "abs cf", round(c["cf"], 3), "FAILS:", fails or "none")
print()
for cell in ["R0", "P2", "W2", "F2", "N2", "H3", "B2"]:
    bb = m(cell, "A-def")
    for arm in cands:
        c = m(cell, arm)
        print(
            cell,
            arm,
            "maeW",
            round(c["mae"] - bb["mae"], 2),
            "| cf",
            None if c["cf"] is None else round(c["cf"] - bb["cf"], 3),
            "| lqx",
            round(c["lqx"] - bb["lqx"], 3),
            "| avail",
            round(c["avail"] - bb["avail"], 4),
            "| FA",
            round(c["fa"] - bb["fa"], 3),
        )
Path(sys.argv[1]).with_name("selection_r0.json").write_text(json.dumps(out, indent=1))
