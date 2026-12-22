"""Why no wear alert fired in the D2-a development run (diagnosis only; development fixtures).

Runs BASE (PHDE, frozen alert rule) on the two fixture wells the Phase D tests already use
(development IDs 102 R0 and 101 P2, T_mon 400), under three inputs:
* plain: the frozen generator's constant-speed readings (as every earlier Phase C/D run);
* D4 + P-2(a): D4 commissioning readings, affinity-normalised before PHDE (as the run);
* D4 raw: the same D4 readings without normalisation.
It reports the first sensor-flag day and sensor, the sensor-check z-scores on days 1-9, and the
alert, flag and credible-day counts. No P2/R0 well 200-399 is generated and nothing is rerun.

Usage: python scripts/phased/d2a_flag_diagnosis.py OUT.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pumpguard.phasec.harness import NOMINAL_SITE, arm_prior  # noqa: E402
from pumpguard.phasec.streams import development_streams  # noqa: E402
from pumpguard.phasec.truthgen import GenerationConfig, generate_well  # noqa: E402
from pumpguard.phased import records  # noqa: E402
from pumpguard.phased.harness import reference_speed_measurement, run_phase_d  # noqa: E402
from pumpguard.twin.phde import PhdeConfig, PhdeEngine  # noqa: E402
from pumpguard.twin.plant import production_table, vibration_calibration  # noqa: E402

CFG = GenerationConfig(t_mon=400)


def _case(meas, speeds, normalise: bool, w_ref) -> dict:
    site = NOMINAL_SITE
    prior = arm_prior("A-def")
    ph = PhdeEngine(
        site,
        prior,
        vibration_calibration(site.speed_rpm, site.n_vanes),
        trip_wear=production_table(site).trip_wear,
        config=PhdeConfig(),
    )
    first, which, z = None, None, []
    for m, s in zip(meas, speeds, strict=True):
        a = ph.step(reference_speed_measurement(m, s, site.speed_rpm) if normalise else m)
        if m.day <= 9:
            z.append([m.day, s / site.speed_rpm, a.check.z_intake, a.check.z_discharge])
        if a.flagged and first is None:
            first, which = m.day, list(a.flagged)
    out = run_phase_d(meas, prior, speeds=speeds if normalise else None)
    days = out["days"]
    err = [abs(d["phde_wear"] - w_ref[d["day"]]) for d in days
           if d["day"] >= 30 and d["phde_wear"] is not None]  # fmt: skip
    return {
        "first_flag_day": first,
        "flagged_sensors": which,
        "z_days_1_9": z,
        "alert_days": sum(d["alert_phde"] for d in days),
        "flag_days": sum(d["flag_phde"] for d in days),
        "credible_days": sum(out["credible"]),
        "days": len(days),
        "wear_mae_day30_on": sum(err) / len(err),
    }


def main() -> int:
    res = {}
    for wid, cell in ((102, "R0"), (101, "P2")):
        st = development_streams(wid)
        plain = generate_well(st, cell, CFG)
        d4, speeds, _ = records.generate_d4_well(st, cell, CFG)
        n_ref = [CFG.speed_rpm] * len(plain.measurements)
        w_ref = plain.truth["w_ref"]
        res[f"{cell}-{wid}"] = {
            "plain": _case(plain.measurements, n_ref, False, w_ref),
            "d4_p2a": _case(d4.measurements, speeds, True, w_ref),
            "d4_raw": _case(d4.measurements, speeds, False, w_ref),
        }
    Path(sys.argv[1]).write_text(json.dumps(res, indent=1))
    for k, v in res.items():
        print(k, {c: (x["first_flag_day"], x["flagged_sensors"], x["alert_days"], x["flag_days"])
                  for c, x in v.items()})  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
