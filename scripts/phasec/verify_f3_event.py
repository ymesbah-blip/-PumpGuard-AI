#!/usr/bin/env python
"""Independent, key-free verification of provisional F3 events (registration 3.4, 3.5).

Does **not** import ``pumpguard`` and never receives an evaluation key or any entropy. For
each provisional F3 well it takes the generator's archived *event state*: the physical
parameters, the event day, the degradation state on that day (wear w for D-H1/D-H3, leakage
coefficient kappa for D-H2) and T_mon. From the registered text alone (the model and the
50-digit checks of ``verify_truthgen.py``, loaded from its file) it rebuilds the well on the
event day and decides whether an operating point is absent:

* uniform-wear families (D-H1, D-H3) and non-degrading cells (N0, N2, uniform model with
  w = 0): G at both ends of the domain in 50-digit arithmetic
  must show no sign change;
* D-H2: the 50-digit domain/bound classification must be ``empty_domain`` or ``no_root``.

Its own floating-point solver must agree (no operating point). Every well gets one explicit
verdict:

* ``confirmed``: both checks show no operating point;
* ``not_confirmed``: the 50-digit check finds an operating point, or is undecided;
* ``float_disagreement``: the 50-digit check confirms but the float solver finds a point;
* ``invalid_input``: a field is missing, malformed, non-finite or inconsistent (for D-H2,
  kappa must equal r_l x day).

Each verdict echoes the SHA-256 of the canonical JSON of the input record it judged, so the
caller can bind every verdict to exactly the state it sent. Only ``confirmed`` confirms; the
caller treats every other verdict, and any absent or malformed entry, as outcome N.

This verifies the event classification given the archived state. Re-simulating the whole
well from its random draws would need the evaluation key, which the verifier never gets.

Usage: python -I scripts/phasec/verify_f3_event.py STATES.json --out VERDICTS.json
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any

_VT_PATH = Path(__file__).resolve().with_name("verify_truthgen.py")
_spec = importlib.util.spec_from_file_location("_phasec_verify_truthgen", _VT_PATH)
assert _spec is not None
assert _spec.loader is not None
vt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vt)

PARAM_KEYS = ("a_h", "a_q", "e_p", "u_pi", "r_d_bar_per_30d", "u_f", "g_rho")
RECORD_KEYS = {
    "well",
    "cell",
    "well_seed_id",
    "event_day",
    "provisional_causes",
    "params",
    "state",
    "t_mon",
}
SCHEMA = "pumpguard.phasec.f3_event_state/1"


def canonical_sha256(rec: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(rec, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def _finite(x: Any) -> bool:
    return isinstance(x, int | float) and not isinstance(x, bool) and math.isfinite(x)


def _validate(rec: Any) -> str | None:
    """Reason the record cannot be judged, or None."""
    if not isinstance(rec, dict) or set(rec) != RECORD_KEYS:
        return "record keys differ from the schema"
    cell = rec["cell"]
    if cell not in vt.CELLS:
        return f"unknown cell {cell!r}"
    fam = vt.CELLS[cell][3]
    sid, day, t_mon = rec["well_seed_id"], rec["event_day"], rec["t_mon"]
    for name, v in (("well_seed_id", sid), ("event_day", day), ("t_mon", t_mon)):
        if not isinstance(v, int) or isinstance(v, bool):
            return f"{name} must be an integer"
    if rec["well"] != f"{cell}/{sid}":
        return "well label does not match cell and seed ID"
    if day < 1 or t_mon < 1:
        return "event_day and t_mon must be positive"
    if "F3" not in (rec["provisional_causes"] or []):
        return "F3 is not among the provisional causes"
    p, st = rec["params"], rec["state"]
    if not isinstance(p, dict) or not isinstance(st, dict):
        return "params and state must be objects"
    for k in PARAM_KEYS:
        if not _finite(p.get(k)):
            return f"parameter {k} missing or non-finite"
    if fam == "D-H2":
        if not _finite(p.get("r_l")) or not _finite(st.get("kappa")):
            return "D-H2 needs finite r_l and kappa"
        if not math.isclose(st["kappa"], p["r_l"] * day, rel_tol=1e-12, abs_tol=1e-15):
            return "kappa differs from r_l x event_day"
    elif fam is None:  # non-degrading cells (N0, N2): the generator keeps w = 0
        if st.get("w") != 0.0 or isinstance(st.get("w"), bool):
            return "non-degrading cell needs w = 0"
    else:
        w = st.get("w")
        if not _finite(w) or not 0.0 <= w <= 0.59:
            return "wear w missing, non-finite or outside [0, 0.59]"
    return None


def judge(rec: Any, m: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"well": rec.get("well") if isinstance(rec, dict) else None}
    try:
        out["input_sha256"] = canonical_sha256(rec)
    except (TypeError, ValueError):
        out["input_sha256"] = None
        return {**out, "verdict": "invalid_input", "reason": "record is not canonical JSON"}
    why = _validate(rec)
    if why is not None:
        return {**out, "verdict": "invalid_input", "reason": why}
    fam = vt.CELLS[rec["cell"]][3]
    p = {k: float(rec["params"][k]) for k in PARAM_KEYS}
    n = vt.N_REF
    wl = vt.well_day(p, rec["event_day"], rec["t_mon"])
    if fam == "D-H2":
        kappa = float(rec["state"]["kappa"])
        cls = vt.decimal_leak_classify(m, p, kappa, wl, n)
        exact = cls["status"] in ("empty_domain", "no_root")
        out["decimal_50_digits"] = cls
        float_none = vt.op_leak(m, p, kappa, wl, n) is None
    else:
        fac = 1.0 - float(rec["state"]["w"])
        exact = bool(vt.decimal_ends_confirm_no_root(m, p, fac, wl, n))
        out["decimal_50_digits"] = {"no_root": exact}
        float_none = vt.op_uniform(m, p, fac, wl, n) is None
    out["float_no_operating_point"] = float_none
    if not exact:
        return {**out, "verdict": "not_confirmed"}
    if not float_none:
        return {**out, "verdict": "float_disagreement"}
    return {**out, "verdict": "confirmed"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("states", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    if any(k == "pumpguard" or k.startswith("pumpguard.") for k in sys.modules):
        raise SystemExit("the verifier must not import pumpguard")
    doc = json.loads(args.states.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        raise SystemExit(f"input schema must be {SCHEMA}")
    nv = vt.nominal_values()
    m = vt.Model(nv)
    nominal_ok = all(
        math.isclose(nv[k], doc["nominal"][k], rel_tol=1e-9)
        for k in ("q_eta_3600_bpd", "q_ref_bpd", "p0_w")
    )
    wells = doc["wells"] if isinstance(doc.get("wells"), list) else []
    verdicts = [judge(rec, m) for rec in wells]
    if not nominal_ok:  # the model the states were generated with is not the registered one
        for v in verdicts:
            if v["verdict"] == "confirmed":
                v["verdict"], v["reason"] = "invalid_input", "nominal values disagree"
    if any(k == "pumpguard" or k.startswith("pumpguard.") for k in sys.modules):
        raise SystemExit("pumpguard was imported during verification")
    summary = {
        "verifier": "scripts/phasec/verify_f3_event.py (no pumpguard import, no key)",
        "schema": SCHEMA,
        "python": sys.version.split()[0],
        "nominal_agrees": nominal_ok,
        "wells": len(wells),
        "verdicts": verdicts,
        "counts": {
            k: sum(v["verdict"] == k for v in verdicts)
            for k in ("confirmed", "not_confirmed", "float_disagreement", "invalid_input")
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(summary["counts"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
