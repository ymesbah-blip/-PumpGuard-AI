"""R-2 readiness dry run on the existing development fixture wells (diagnostic only).

Applies :mod:`pumpguard.phased.readiness` to the two fixture wells earlier Phase D tests and
the D-63 diagnosis already use (development IDs 102 R0 and 101 P2, T_mon 400):

* BASE at constant speed (dry-run summary);
* BASE-invariance: BASE on the D4 well with P-2(a) preprocessing against BASE on the same
  well at constant speed (the D-63 setup defect), consumer by consumer;
* D2A on the D4 well (dry-run summary with fallback reasons);
* IC-2 threshold stability on the well's commissioning fit (30 perturbations, 1e-13 relative
  flow, seed 0).

No new well ID, no planning or evaluation well; nothing is rerun and no result changes.

Usage: python scripts/phased/readiness_dry_run.py OUT.json
OUT.json must not exist: an archived result is never overwritten.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pumpguard.phasec.harness import arm_prior  # noqa: E402
from pumpguard.phasec.streams import development_streams  # noqa: E402
from pumpguard.phasec.truthgen import GenerationConfig, generate_well  # noqa: E402
from pumpguard.phased import d2a, readiness, records  # noqa: E402
from pumpguard.phased.harness import run_phase_d  # noqa: E402

CFG = GenerationConfig(t_mon=400)


def _ic2(d4, speeds) -> dict:
    curve = d2a.CurveModel.phase_c()
    rows = [
        (m.day, s, m.flow_bpd * d2a.BPD_TO_M3S,
         float(d2a.measured_head(np.array([m.intake_bar]), np.array([m.discharge_bar]), curve)[0]))
        for m, s in zip(d4.measurements[1:29], speeds[1:29], strict=True)
    ]  # fmt: skip
    t, n, q, h = (np.array([r[i] for r in rows], dtype=float) for i in range(4))
    return readiness.threshold_stability(
        lambda qq: d2a.fit_commissioning(n, qq, h, eiv_correction=True, t=t).grad_norm,
        q,
        d2a.IC2_GRAD_MAX,
    )


def main() -> int:
    out = Path(sys.argv[1])
    if out.exists():
        raise SystemExit(f"{out} already exists; archived results are never overwritten")
    prior = arm_prior("A-def")
    res = {}
    for wid, cell in ((102, "R0"), (101, "P2")):
        plain = generate_well(development_streams(wid), cell, CFG)
        d4, speeds, _ = records.generate_d4_well(development_streams(wid), cell, CFG)
        inv = readiness.base_invariance(
            d4.measurements, prior, speeds=speeds, reference=plain.measurements
        )
        d2a_out = run_phase_d(d4.measurements, prior, option="D2A", speeds=speeds)
        base_out = run_phase_d(plain.measurements, prior)
        res[f"{cell}-{wid}"] = {
            "base_constant_speed": readiness.dry_run_summary(base_out),
            "base_invariance_d4_p2a": inv,
            "d2a_d4": readiness.dry_run_summary(d2a_out),
            "ic2_threshold_stability": _ic2(d4, speeds),
        }
    payload = json.dumps(res, indent=1, allow_nan=False) + "\n"
    # Another process can create the destination while the diagnostics are running.
    try:
        with out.open("x", encoding="utf-8") as stream:
            stream.write(payload)
    except FileExistsError as exc:
        raise SystemExit(f"{out} already exists; archived results are never overwritten") from exc
    for k, v in res.items():
        inv = v["base_invariance_d4_p2a"]
        print(k, "BASE invariant:", inv["all_identical"],
              "| first flag:", inv["transformed"]["first_flag_day"],
              "| IC-2 knife-edge:", v["ic2_threshold_stability"]["knife_edge"])  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
