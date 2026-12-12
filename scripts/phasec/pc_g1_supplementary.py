#!/usr/bin/env python
"""PC-G1 supplementary evidence for the owner's targeted review (2026-12-12 18:54Z).

Separate from, and does not replace, the original package run at 77d17b8. It records:

1. D-H2 F3 verification: constructed known-answer cases (empty admissible domain, no root in
   a nonempty domain, roots inside and just outside both domain ends), generator verdict vs
   the independent verifier's 50-digit classification; the uniform-family end check; the
   rule that an unconfirmed F3 is outcome N.
2. Truth-randomisation coverage: the field audit, the legitimate pipelines on donors that
   differ in every hidden field (four arms), and one positive control per hidden field.
3. Regression: the full 850-well development export regenerated from this commit and
   compared byte for byte with the original export (SHA-256 8bc2c15a...), and the updated
   verifier re-run on the original export.

Development seeds only. No evaluation seed ID, no key.

Usage: python scripts/phasec/pc_g1_supplementary.py --original EXPORT --out DIR --scratch DIR
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import json
import subprocess
import sys
import time
from dataclasses import fields, replace
from pathlib import Path
from typing import Any

import numpy as np
import scipy

from pumpguard.phasec import truthgen
from pumpguard.phasec.controls import (
    HIDDEN_FIELDS,
    PERMITTED_FIELDS,
    randomised_truth,
    truth_randomisation_identity,
)
from pumpguard.phasec.harness import arm_prior, run_engines
from pumpguard.phasec.model import N_REF_RPM, AsInstalledCurve
from pumpguard.phasec.streams import development_streams
from pumpguard.phasec.truthgen import (
    CELLS,
    NoOperatingPoint,
    WellRealisation,
    apply_f3_verification,
    export_document,
    generate_well,
    solve_leakage,
    solve_uniform,
    well_on_day,
)

ROOT = Path(__file__).resolve().parents[2]
VERIFIER = ROOT / "scripts" / "phasec" / "verify_truthgen.py"
ORIGINAL_SHA = "8bc2c15a88a5949b703219105eb2a670add564f99334c125f1e0fb7df4cb4fee"


def load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def vw(w: truthgen.WellState) -> dict[str, float]:
    return {"p_r": w.reservoir_pa, "pi": w.pi_m3s_per_pa, "k": w.friction_pa_per_m3s2,
            "rho": w.density, "p_wh": w.wellhead_pa, "lift": w.lift_m}  # fmt: skip


P0 = dict.fromkeys(("a_h", "a_q", "e_p", "u_pi", "r_d_bar_per_30d", "u_f", "g_rho"), 0.0)


def f3_cases(v: Any) -> list[dict[str, Any]]:
    m = v.Model(v.nominal_values())
    c = AsInstalledCurve()
    base = well_on_day(generate_well(development_streams(0), "R0", measure_until=2).params, 0,
                       truthgen.GenerationConfig())  # fmt: skip
    out = []

    def record(name: str, kappa: float, well: truthgen.WellState, expected: str) -> None:
        op = solve_leakage(c, kappa, well, N_REF_RPM, None)
        gen = "no_operating_point" if isinstance(op, NoOperatingPoint) else "root_exists"
        ver = v.decimal_leak_classify(m, P0, kappa, vw(well), N_REF_RPM)
        flt = v.op_leak(m, P0, kappa, vw(well), N_REF_RPM)
        agree = (gen == "root_exists") == (ver["status"] == "root_exists") and (
            (flt is not None) == (gen == "root_exists")
        )
        out.append({"case": name, "family": "D-H2", "kappa": kappa, "expected": expected,
                    "generator": gen, "verifier_50_digit": ver["status"],
                    "verifier_float_bisection": "root_exists" if flt else "no_operating_point",
                    "agree": agree, "as_expected": ver["status"] == expected})  # fmt: skip

    record("empty admissible domain", 50.0, base, "empty_domain")
    record("no root: pump cannot lift at smallest admissible flow", 0.3,
           replace(base, wellhead_pa=base.wellhead_pa + 400e5), "no_root")  # fmt: skip
    kappa = 0.3
    lo = truthgen._admissible_low(c, kappa, N_REF_RPM)
    hi = c.q_max(N_REF_RPM)
    leak = truthgen._leak(c, kappa, N_REF_RPM)
    for name, frac, exp in (
        ("interior root", 0.5, "root_exists"),
        ("root 1e-7 inside the upper end", 1 - 1e-7, "root_exists"),
        ("root 1e-7 beyond the upper end", 1 + 1e-7, "no_root"),
        ("root 1e-7 inside the lower end", 1e-7, "root_exists"),
        ("root below the lower end", -1e-3, "no_root"),
    ):
        qi = lo + frac * (hi - lo)
        q = max(qi - float(leak(qi)), 0.0)
        rg = base.density * 9.80665
        p_wh = (float(c.head(qi, N_REF_RPM)) * rg - rg * base.lift_m
                - base.friction_pa_per_m3s2 * q * q + float(base.intake_pa(q)))  # fmt: skip
        record(name, kappa, replace(base, wellhead_pa=p_wh), exp)
    # uniform family
    for fac, exp in ((0.3, True), (1.0, False)):
        op = solve_uniform(c, fac, base, N_REF_RPM)
        conf = v.decimal_ends_confirm_no_root(m, P0, fac, vw(base), N_REF_RPM)
        out.append({"case": f"uniform wear, head factor {fac}", "family": "D-H1/D-H3",
                    "generator": "no_operating_point" if isinstance(op, NoOperatingPoint)
                    else "root_exists",
                    "verifier_50_digit_absence_confirmed": conf,
                    "agree": isinstance(op, NoOperatingPoint) == conf,
                    "as_expected": conf == exp})  # fmt: skip
    return out


def isolation(leaky: Any) -> dict[str, Any]:
    days = 200
    base = generate_well(development_streams(3), "P2", measure_until=days)
    donors = [
        generate_well(development_streams(4), "P2", measure_until=days),
        generate_well(development_streams(9), "W3", measure_until=days),
        replace(generate_well(development_streams(5), "P2", measure_until=days),
                status="numerical_failure", event=None,
                numerical_failure={"day": 77, "diagnostic": "constructed donor"}),
    ]  # fmt: skip
    names = {f.name for f in fields(WellRealisation)}
    cover = {f: [repr(getattr(d, f)) != repr(getattr(base, f)) for d in donors]
             for f in sorted(HIDDEN_FIELDS)}  # fmt: skip
    legit = {}
    for arm in ("A-def", "A-match", "A-0.5", "A-2"):
        r = truth_randomisation_identity(
            lambda x, a=arm: run_engines(x.measurements, arm_prior(a)), base, donors
        )
        legit[arm] = {"identical": r["identical"], "sha256": r["sha256"][0]}
    per_field = {}
    for f in sorted(HIDDEN_FIELDS):
        r = truth_randomisation_identity(leaky.field_leak(f), base, donors)
        per_field[f] = {"detected": not r["identical"], "distinct_outputs": len(set(r["sha256"]))}
    orig = truth_randomisation_identity(leaky.leaky_pipeline, base, donors)
    rt = randomised_truth(base, donors[2])
    return {
        "field_audit": {
            "all_fields": sorted(names),
            "permitted_held_fixed": sorted(PERMITTED_FIELDS),
            "hidden_randomised": sorted(HIDDEN_FIELDS),
            "complete_and_disjoint": names == HIDDEN_FIELDS | PERMITTED_FIELDS
            and not HIDDEN_FIELDS & PERMITTED_FIELDS,
            "randomised_copy_takes_status_and_numerical_failure": rt.status == "numerical_failure"
            and rt.numerical_failure is donors[2].numerical_failure,
        },
        "base_well": {"cell": "P2", "seed_id": 3, "days": days},
        "donors": [
            "P2 seed 4",
            "W3 seed 9 (rejected attempt 0)",
            "P2 seed 5 with a constructed numerical-failure outcome",
        ],  # fmt: skip
        "donor_differs_from_base_per_hidden_field": cover,
        "legitimate_pipelines_identical": legit,
        "per_field_positive_controls": per_field,
        "original_positive_control_detected": not orig["identical"],
    }


def regression(original: Path, scratch: Path) -> dict[str, Any]:
    t = time.time()
    rs = [generate_well(development_streams(s), c) for c in CELLS for s in range(50)]
    scratch.mkdir(parents=True, exist_ok=True)
    new = scratch / "pc_g1_export_regenerated.json.gz"
    with gzip.open(new, "wt", encoding="utf-8") as fh:  # same writer as the original run
        json.dump(export_document(rs), fh)
    # gzip headers carry a timestamp, so compare the decompressed JSON bytes
    a = hashlib.sha256(gzip.decompress(original.read_bytes())).hexdigest()
    b = hashlib.sha256(gzip.decompress(new.read_bytes())).hexdigest()
    return {
        "original_export_sha256_gz": hashlib.sha256(original.read_bytes()).hexdigest(),
        "original_matches_recorded_hash": hashlib.sha256(original.read_bytes()).hexdigest()
        == ORIGINAL_SHA,
        "decompressed_sha256_original": a,
        "decompressed_sha256_regenerated": b,
        "identical": a == b,
        "wells": len(rs),
        "runtime_s": round(time.time() - t, 1),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--original", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--scratch", type=Path, required=True)
    args = ap.parse_args(argv)
    v = load(VERIFIER, "phasec_verifier")
    leaky = load(ROOT / "tests" / "phasec_leaky_engine.py", "phasec_leaky_engine")
    args.out.mkdir(parents=True, exist_ok=True)
    cases = f3_cases(v)
    r0 = generate_well(development_streams(0), "R0", measure_until=5)
    f3 = replace(r0, event=truthgen.Event(r0.event.day, ("F3",)))
    iso = isolation(leaky)
    reg = regression(args.original, args.scratch)
    ver_out = args.out / "verifier_rerun_on_original_export.json"
    proc = subprocess.run([sys.executable, "-I", str(VERIFIER), str(args.original), "--out",
                           str(ver_out)], capture_output=True, text=True)  # fmt: skip
    summary = {
        "title": "PC-G1 supplementary evidence (targeted review); development seeds only",
        "environment": {
            "commit": git("rev-parse", "HEAD"),
            "working_tree_clean": git("status", "--porcelain", "--untracked-files=no") == "",
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "scipy": scipy.__version__,
        },  # fmt: skip
        "f3_constructed_cases": cases,
        "f3_all_agree_and_as_expected": all(c["agree"] and c["as_expected"] for c in cases),
        "unconfirmed_f3_rule": {
            "confirmed_stays_F3": apply_f3_verification(f3, True).event is not None,
            "unconfirmed_becomes_N": apply_f3_verification(f3, False).status == "numerical_failure",
            "no_verdict_becomes_N": apply_f3_verification(f3, None).status == "numerical_failure",
        },
        "isolation": iso,
        "regression": reg,
        "verifier_rerun_on_original_export": {
            "exit": proc.returncode,
            "stdout": proc.stdout.strip(),
        },  # fmt: skip
    }
    (args.out / "supplementary_summary.json").write_text(
        json.dumps(summary, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    brief = {"f3": summary["f3_all_agree_and_as_expected"], "regression": reg["identical"]}
    print(json.dumps(brief), proc.stdout.strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
