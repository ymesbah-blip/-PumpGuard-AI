import json
import sys
from pathlib import Path

a = json.loads(Path(sys.argv[1]).read_text())["descriptive"]
arms = sys.argv[2].split(",")
cells = sys.argv[3].split(",") if len(sys.argv) > 3 else ["R0", "P2", "W2", "F2", "N2", "H3", "B2"]


def pt(x):
    if isinstance(x, dict):
        for k in ("point", "rate", "coverage", "exceedance", "mean"):
            if k in x and not isinstance(x[k], dict):
                return x[k]
    return x


def r(v, m=1, d=3):
    try:
        return round(v * m, d)
    except Exception:
        return v


print(
    "cell arm | maeW_pp | FA | avail | brier365 | covFin(n) | covOpen | openShare"
    " | LQexc | width | IS"
)
for cell in cells:
    for arm in arms:
        c = a[cell][arm]["phde"]
        rr = c["rul"]
        b = rr["brier"].get("365") if rr.get("brier") else None
        b = b["decomposition"]["brier"] if b else None
        cf, co, lq = rr["coverage_finite"], rr["coverage_open"], rr["lower_quantile"]
        n_f, n_o = cf.get("n") or 0, co.get("n") or 0
        av = c["availability"]
        print(
            cell,
            arm,
            "|",
            r(pt(c["mae_wref"]), 100, 2),
            "|",
            r(pt(c["false_alert"])),
            "|",
            f"{av['available']}/{av['eligible']}",
            "|",
            r(b, 1, 4),
            "|",
            f"{r(cf.get('coverage'))}({n_f})",
            "|",
            r(co.get("coverage")),
            "|",
            r(n_o / (n_f + n_o) if n_f + n_o else None),
            "|",
            r(lq.get("exceedance")),
            "|",
            r(pt(rr["finite_width_mean"]), 1, 1),
            "|",
            r(pt(rr.get("interval_score_finite_observed")), 1, 1),
        )
