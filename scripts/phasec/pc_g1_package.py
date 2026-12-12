#!/usr/bin/env python
"""PC-G1 evidence package: the truth generator on development seeds only.

Generates every Phase C cell on development seed IDs 0..N-1 with the public development
entropy, checks physical consistency, runs the independent verifier on the export, and runs
the isolation controls (truth randomisation, positive leakage controls, instrumentation,
commissioning causality, oracle confinement). Writes:

* ``OUT/package_summary.json`` (committed);
* ``OUT/verifier_summary.json`` (committed);
* ``RAW/pc_g1_export.json.gz`` (the full truth export; kept outside the repository, its
  SHA-256 is in the summary).

No evaluation seed ID is generated and no evaluation key is read.

Usage: python scripts/phasec/pc_g1_package.py --wells 30 --out docs/results/phase-c/pc-g1 \
           --raw /path/outside/repo
"""

from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import json
import math
import platform
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import scipy

from pumpguard.phasec.controls import import_violations, truth_randomisation_identity
from pumpguard.phasec.harness import (
    PHDE_GROWTH_CLIP,
    arm_prior,
    canonical_bytes,
    commissioning_baseline,
    run_engines,
)
from pumpguard.phasec.model import N_REF_RPM, AsInstalledCurve, nominal
from pumpguard.phasec.oracle import ORACLE_LIMITATION, oracle_site
from pumpguard.phasec.streams import DEV_SEED_RANGE, development_streams
from pumpguard.phasec.truthgen import (
    CELLS,
    GenerationConfig,
    WellRealisation,
    erosive_path,
    export_document,
    generate_well,
    leakage_w_ref,
)
from pumpguard.twin.plant import EspSite
from pumpguard.units import m3s_to_bpd

ROOT = Path(__file__).resolve().parents[2]
VERIFIER = ROOT / "scripts" / "phasec" / "verify_truthgen.py"
LEAKY = ROOT / "tests" / "phasec_leaky_engine.py"


def git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def cell_stats(rs: list[WellRealisation]) -> dict[str, Any]:
    rej = collections.Counter(f"{c}: {why}" for r in rs for _, c, why in r.rejections)
    prim = collections.Counter(r.event.primary for r in rs if r.event)
    allc = collections.Counter(c for r in rs if r.event for c in r.event.causes)
    days = [r.event.day for r in rs if r.event]
    n = len(rs)
    attempts = sum(r.attempts_used for r in rs)
    return {
        "wells": n,
        "valid": sum(r.status == "valid" for r in rs),
        "generation_failures": sum(r.status == "generation_failure" for r in rs),
        "numerical_failures": sum(r.status == "numerical_failure" for r in rs),
        "attempts": attempts,
        "acceptance_rate_per_attempt": (n - sum(r.status == "generation_failure" for r in rs))
        / attempts,
        "rejections": dict(sorted(rej.items())),
        "events_primary": dict(sorted(prim.items())),
        "events_all_causes": dict(sorted(allc.items())),
        "simultaneous_events": sum(bool(r.event and len(r.event.causes) > 1) for r in rs),
        "censored_at_t_truth": sum(r.censored for r in rs),
        "event_day_median": float(np.median(days)) if days else None,
        "events_before_t_mon": sum(d < r.config.t_mon for d, r in zip(days, rs, strict=False)),
    }


def physics_checks(by_cell: dict[str, list[WellRealisation]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    ident = 0.0
    n_days = 0
    bad_validity = 0
    meas_on_event = 0
    meas_count_wrong = 0
    for cell, rs in by_cell.items():
        spec = CELLS[cell]
        for r in rs:
            if r.status != "valid":
                continue
            t = r.truth
            ok = np.isfinite(t["q_bpd"])
            n_days += int(ok.sum())
            bad_validity += int(
                np.sum(~((t["head_m"][ok] > 0) & (t["power_w"][ok] > 0)
                         & (t["eta"][ok] >= 0) & (t["eta"][ok] < 1)))
            )  # fmt: skip
            if spec.hydraulic in ("D-H1", "D-H3", None):
                k = ok & np.isfinite(t["d_tot"]) & np.isfinite(t["delta_op"])
                lhs = t["d_tot"][k]
                rhs = t["w"][k] + t["delta_op"][k] - t["w"][k] * t["delta_op"][k]
                if lhs.size:
                    ident = max(ident, float(np.max(np.abs(lhs - rhs))))
            last = r.event.day - 1 if r.event else r.config.t_truth
            expect = min(r.measure_until, last)
            meas_count_wrong += len(r.measurements) != expect
            if r.event and any(m.day >= r.event.day for m in r.measurements):
                meas_on_event += 1
    out["operating_days_checked"] = n_days
    out["physical_validity_violations_at_operating_point"] = bad_validity
    out["max_abs_error_identity_d_tot"] = ident
    out["wells_with_measurement_on_or_after_event_day"] = meas_on_event
    out["wells_with_wrong_measurement_count"] = meas_count_wrong
    # non-degrading
    nd = [r for c in ("N0", "N2") for r in by_cell.get(c, []) if r.status == "valid"]
    out["non_degrading_wells_with_nonzero_w_b_or_w_ref"] = sum(
        bool(np.any(r.truth["w"] != 0) or np.any(r.truth["b"] != 0)
             or np.any(r.truth["w_ref"][np.isfinite(r.truth["w_ref"])] != 0))
        for r in nd
    )  # fmt: skip
    # matching
    m_err = []
    for r in by_cell.get("H2", []):
        if r.params and r.params.r_l is not None:
            c = AsInstalledCurve(r.params.a_h, r.params.a_q, r.params.e_p)
            w = leakage_w_ref(c, r.params.r_l * 365)
            m_err.append(abs((w or math.nan) - r.params.wear_rate * 365))
    out["max_abs_error_d_h2_matching"] = max(m_err) if m_err else None
    e_err = []
    cfg = GenerationConfig()
    for cell in ("H3", "C2"):
        for r in by_cell.get(cell, [])[:10]:
            if r.params and r.params.k_e is not None:
                w = erosive_path(r.params.k_e, cfg)
                e_err.append(abs((w or math.nan) - r.params.wear_rate * 365))
    out["max_abs_error_d_h3_matching_first_10_per_cell"] = max(e_err) if e_err else None
    # D-M2 vs D-M1 failure day (same seed: same onset, growth and hydraulic path)
    same = diff = 0
    for a, b in zip(by_cell.get("R0", []), by_cell.get("B2", []), strict=False):
        if a.event and b.event and a.event.causes == ("F1",) == b.event.causes:
            if a.event.day == b.event.day:
                same += 1
            else:
                diff += 1
    out["d_m2_vs_d_m1_bearing_failure_day"] = {"equal": same, "different": diff}
    # common random numbers across cells
    crn = all(
        (a.params.wear_rate, a.params.onset_day) == (b.params.wear_rate, b.params.onset_day)
        for a, b in zip(by_cell["R0"], by_cell["P3"], strict=True)
        if a.params and b.params and not a.rejections and not b.rejections
    )
    out["common_random_numbers_r0_vs_p3"] = crn
    return out


def isolation_checks(by_cell: dict[str, list[WellRealisation]], n_wells: int) -> dict[str, Any]:
    cells = ("P2", "W2", "F2", "R0")
    pool = [r for c in cells for r in by_cell[c][:n_wells] if r.status == "valid"]
    pool = [r for r in pool if len(r.measurements) >= 200]
    res: dict[str, Any] = {"truth_randomisation": {}, "wells": [r.well_seed_id for r in pool]}
    for arm in ("A-def", "A-match", "A-0.5", "A-2"):
        ok = []
        for i, r in enumerate(pool[:n_wells]):
            donors = [d for d in pool if d.params != r.params][:3]
            r200 = _trim(r, 200)
            out = truth_randomisation_identity(
                lambda x, a=arm: run_engines(x.measurements, arm_prior(a)),
                r200,
                [_trim(d, 200) for d in donors],
            )
            ok.append(out["identical"])
            if i == 0:
                res["truth_randomisation"][f"{arm}_sha256_example"] = out["sha256"][0]
        res["truth_randomisation"][arm] = {"wells": len(ok), "identical": sum(ok)}
    import importlib.util

    spec = importlib.util.spec_from_file_location("phasec_leaky_engine", LEAKY)
    assert spec is not None
    assert spec.loader is not None
    leaky = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(leaky)
    r0 = _trim(pool[0], 200)
    donors = [_trim(d, 200) for d in pool[1:4]]
    res["positive_control_dynamic_detected"] = not truth_randomisation_identity(
        leaky.leaky_pipeline, r0, donors
    )["identical"]
    res["positive_control_static_violations"] = import_violations(LEAKY.read_text("utf-8"))
    res["harness_static_violations"] = import_violations(
        (ROOT / "src" / "pumpguard" / "phasec" / "harness.py").read_text("utf-8")
    )
    # instrumentation identity
    inst_ok = []
    clipped = sources = 0
    rate_neg = {"phde": 0, "kalman": 0}
    for r in pool[:n_wells]:
        r2 = _trim(r, 365)
        plain = run_engines(r2.measurements, arm_prior("A-def"))
        inst = run_engines(r2.measurements, arm_prior("A-def"), instrument=True)
        block = inst.pop("instrumentation")
        inst_ok.append(canonical_bytes(plain) == canonical_bytes(inst))
        for b in block:
            sources += b["growth_source"] == "trend"
            clipped += b["growth_clipped_derived"]
            rate_neg[b["engine"]] += b["belief"]["wear_rate_per_day"] < 0
    res["instrumentation_byte_identity"] = {"wells": len(inst_ok), "identical": sum(inst_ok)}
    res["instrumentation_observed"] = {
        "phde_growth_source_trend_assessments": sources,
        "phde_growth_clipped_derived": clipped,
        "negative_wear_rate_in_belief": rate_neg,
    }
    # clipping of negative wear (section 7.2)
    neg = {"phde_min_wear": math.inf, "kalman_min_wear": math.inf, "wells": 0}
    for r in by_cell["P2"][:n_wells]:
        if r.status != "valid" or r.delta_ref is None or r.delta_ref >= 0:
            continue
        o = run_engines(_trim(r, 365).measurements, arm_prior("A-def"))
        ph = [d["phde_wear"] for d in o["days"] if d["phde_wear"] is not None]
        neg["phde_min_wear"] = min(neg["phde_min_wear"], min(ph))
        kal = min(d["kalman_wear"] for d in o["days"])
        neg["kalman_min_wear"] = min(neg["kalman_min_wear"], kal)
        neg["wells"] += 1
    res["negative_wear_clipping"] = neg
    # commissioning causality
    from dataclasses import replace

    r = pool[0]
    base = commissioning_baseline(r.measurements)
    late = [replace(m, flow_bpd=m.flow_bpd + 50) if m.day >= 16 else m for m in r.measurements]
    early = [replace(m, flow_bpd=m.flow_bpd + 50) if m.day == 5 else m for m in r.measurements]
    res["commissioning_causality"] = {
        "identical_after_perturbing_day_16_on": commissioning_baseline(late) == base,
        "positive_control_day_5_changes_baseline": commissioning_baseline(early) != base,
    }
    # oracle
    o_site = oracle_site(pool[0].params)
    res["oracle"] = {
        "limitation": ORACLE_LIMITATION,
        "a_orc_prior_equals_a_def": arm_prior("A-orc") == arm_prior("A-def"),
        "a_orc_site_differs_from_nominal": o_site.pump != EspSite().pump,
    }
    res["phde_growth_clip_bounds"] = list(PHDE_GROWTH_CLIP)
    return res


def _trim(r: WellRealisation, days: int) -> WellRealisation:
    from dataclasses import replace

    return replace(r, measurements=r.measurements[:days])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--wells", type=int, default=30)
    ap.add_argument("--iso-wells", type=int, default=6)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--raw", type=Path, required=True)
    args = ap.parse_args(argv)
    if not 0 < args.wells <= DEV_SEED_RANGE[1] + 1:
        raise SystemExit("development seed IDs 0-999 only")
    t0 = time.time()
    log: list[str] = []
    by_cell: dict[str, list[WellRealisation]] = {}
    for cell in CELLS:
        t = time.time()
        by_cell[cell] = [generate_well(development_streams(s), cell) for s in range(args.wells)]
        log.append(f"{cell}: {args.wells} wells in {time.time() - t:.1f} s")
        print(log[-1], flush=True)
    allr = [r for rs in by_cell.values() for r in rs]
    assert all(DEV_SEED_RANGE[0] <= r.well_seed_id <= DEV_SEED_RANGE[1] for r in allr)
    args.raw.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    raw = args.raw / "pc_g1_export.json.gz"
    with gzip.open(raw, "wt", encoding="utf-8") as fh:
        json.dump(export_document(allr), fh)
    ver_out = args.out / "verifier_summary.json"
    t = time.time()
    proc = subprocess.run(
        [sys.executable, "-I", str(VERIFIER), str(raw), "--out", str(ver_out)],
        capture_output=True, text=True,
    )  # fmt: skip
    dt = time.time() - t
    log.append(f"verifier: exit {proc.returncode} in {dt:.1f} s: {proc.stdout.strip()}")
    print(log[-1], flush=True)
    t = time.time()
    iso = isolation_checks(by_cell, args.iso_wells)
    log.append(f"isolation checks in {time.time() - t:.1f} s")
    nom = nominal()
    summary = {
        "title": "PC-G1 evidence package (development seeds only; synthetic)",
        "environment": {
            "commit": git("rev-parse", "HEAD"),
            "working_tree_clean": git("status", "--porcelain", "--untracked-files=no") == "",
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "platform": platform.platform(),
            "tags": {t_: git("rev-parse", f"{t_}^{{commit}}") for t_ in ("v0.5.0", "v0.5-g6-run")},
        },
        "seeds": {"entropy": "development (public)", "seed_ids": [0, args.wells - 1]},
        "config": export_document([])["config"],
        "nominal": {
            "q_eta_3600_bpd": m3s_to_bpd(nom.q_eta_3600),
            "q_ref_bpd": m3s_to_bpd(nom.q_ref),
            "eta_max": nom.eta_max,
            "q_ref_in_nominal_range_at_n_ref": bool(875 < m3s_to_bpd(nom.q_ref) < 1458.4),
            "n_ref_rpm": N_REF_RPM,
        },
        "cells_descriptive": {c: cell_stats(rs) for c, rs in by_cell.items()},
        "physics": physics_checks(by_cell),
        "isolation": iso,
        "verifier": json.loads(ver_out.read_text()) if ver_out.exists() else None,
        "raw_export": {"file": raw.name, "sha256": sha256(raw), "bytes": raw.stat().st_size},
        "runtime_s": round(time.time() - t0, 1),
        "log": log,
    }
    (args.out / "package_summary.json").write_text(
        json.dumps(summary, indent=1, sort_keys=True, default=str) + "\n", encoding="utf-8"
    )
    print(json.dumps({"verifier": summary["verifier"]["result"] if summary["verifier"] else None,
                      "runtime_s": summary["runtime_s"]}))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
