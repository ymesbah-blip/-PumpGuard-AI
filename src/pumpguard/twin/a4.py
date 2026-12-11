"""v0.6 Phase A, A4: oracle prior versus the registered independent prior (D-35).

Implements ``docs/research/v06-a4-preregistration.md``. The same wells run twice; the arms
differ only in the prior given to the twin's engines and advisor:

* arm ``O``: the simulator's truth prior ``FleetPrior()``, passed explicitly (research
  comparison only);
* arm ``I``: :data:`~pumpguard.twin.a4_prior.A4_INDEPENDENT_PRIOR`.

Simulator ground truth is read only to score. The registered seeds (20000-20019 and
21000-21019) run only with ``registered=True`` from a clean working tree and only after the
owner's separate execution approval; every other run is limited to seeds below 1000.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import platform
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .a4_prior import A4_INDEPENDENT_PRIOR
from .advisor import RUL_INTERVAL, AdvisorConfig, DegradationBelief, WorkoverAdvisor
from .economics import Economics
from .estimator import TwinEstimator
from .phde import PhdeConfig, PhdeEngine
from .plant import EspPlant, FleetPrior, Measurement
from .simulation import DISCLAIMER
from .validation import CASES, WearAlertRule, case_well

__all__ = [
    "ARMS",
    "ENGINES",
    "REGISTERED",
    "SCENARIOS",
    "SMOKE",
    "A4Config",
    "A4Result",
    "measurement_digest",
    "run_a4",
    "score_assessment",
    "well_args",
    "write_a4",
]

SCENARIOS = ("fleet", "healthy", "wear", "bearing", "drift")
ENGINES = ("phde", "kalman")
ARMS = ("O", "I")
FLEET_UNIT = 4


@dataclass(frozen=True)
class A4Config:
    """Everything that defines a run (registration sections 4-7)."""

    n_wells: int = 20
    days: int = 365
    case_seed_base: int = 20000
    fleet_seed_base: int = 21000
    truth_days: int = 2000
    assess_every: int = 14
    advisor_particles: int = 300
    n_boot: int = 2000
    boot_seed: int = 20261211
    scenarios: tuple[str, ...] = SCENARIOS

    def seeds(self) -> list[int]:
        out = []
        for sc in self.scenarios:
            base = self.fleet_seed_base if sc == "fleet" else self.case_seed_base
            out += [base + w for w in range(self.n_wells)]
        return out


#: The registered run (D-35). Runs only with ``registered=True``.
REGISTERED = A4Config()
#: Smoke run: seeds 900-902, outputs discarded (registration section 9).
SMOKE = A4Config(n_wells=3, case_seed_base=900, fleet_seed_base=900, n_boot=200)


def priors() -> dict[str, FleetPrior]:
    """The two arms' twin priors. Arm O is the truth prior, passed explicitly."""
    return {"O": FleetPrior(), "I": A4_INDEPENDENT_PRIOR}


def well_args(scenario: str, well: int, cfg: A4Config) -> dict[str, Any]:
    """Plant arguments of one well (registration section 4)."""
    if scenario == "fleet":
        seed = cfg.fleet_seed_base + well
        life = FleetPrior().sample(np.random.default_rng([seed, FLEET_UNIT, 99]))
        return {"seed": seed, "unit": FLEET_UNIT, "life": life, "drifts": ()}
    if scenario not in CASES:
        raise ValueError(f"unknown scenario {scenario!r}; choose from {SCENARIOS}")
    return case_well(scenario, well, cfg.case_seed_base)


def _plant(args: dict[str, Any]) -> EspPlant:
    return EspPlant(
        seed=args["seed"], unit=args["unit"], first_life=args["life"], drifts=args["drifts"]
    )


def true_event_day(args: dict[str, Any], truth_days: int) -> int | None:
    """First modeled failure of the untouched well, or ``None`` (right-censored)."""
    plant = _plant(args)
    for day in range(1, truth_days + 1):
        plant.advance(day)
        if plant.failure() is not None:
            return day
    return None


def measurement_digest(ms: list[Measurement]) -> str:
    """SHA-256 of a well's daily measurement stream (exact float repr)."""
    h = hashlib.sha256()
    for m in ms:
        h.update(json.dumps(asdict(m), sort_keys=True).encode())
        h.update(b"\n")
    return h.hexdigest()


def score_assessment(
    low: float | None,
    high: float | None,
    horizon: int,
    day: int,
    event_day: int | None,
    truth_days: int,
) -> tuple[str, bool]:
    """Score one RUL interval (registration section 6.2).

    Returns ``(result, open_only)`` where ``result`` is ``"covered"``, ``"miss"`` or
    ``"unscorable"`` and ``open_only`` is true when the interval covers only because its
    upper end is open. The end of the truth window is never a failure.
    """
    lo = float(horizon) if low is None else float(low)
    hi = None if high is None else float(high)
    if event_day is not None:
        t = float(event_day - day)
        if t < lo:
            return "miss", False
        if hi is None:
            return "covered", True
        return ("covered", False) if t <= hi else ("miss", False)
    c = float(truth_days - day)  # censored: all we know is T > c
    if hi is not None:
        return ("miss", False) if hi <= c else ("unscorable", False)
    return ("covered", True) if lo <= c else ("unscorable", False)


def _run_arm(
    args: dict[str, Any],
    prior: FleetPrior,
    cfg: A4Config,
    event_day: int | None,
) -> dict[str, Any]:
    """One well under one arm: daily estimates, alerts and RUL assessments per engine."""
    plant = _plant(args)
    site, cal, trip = plant.site, plant.calibration, plant.table.trip_wear
    ph = PhdeEngine(site, prior, cal, trip_wear=trip, config=PhdeConfig())
    kf = TwinEstimator(site, prior, cal, trip_wear=trip)
    advise = WorkoverAdvisor(
        plant.table, Economics(), prior, AdvisorConfig(n_particles=cfg.advisor_particles)
    )
    rules = {e: WearAlertRule() for e in ENGINES}
    first_alert: dict[str, int | None] = dict.fromkeys(ENGINES)
    false_alert = dict.fromkeys(ENGINES, False)
    days, assess, measurements = [], [], []
    for day in range(1, cfg.days + 1):
        plant.advance(day)
        if plant.failure() is not None:
            break
        m = plant.measure(day)
        measurements.append(m)
        a = ph.step(m)
        k = kf.step(m)
        h = a.hydraulic
        bel = a.belief
        b_phde = None if bel is None or a.bearing.status == "insufficient_history" else bel.bearing
        w_true, b_true = plant.pump.wear, plant.pump.bearing
        days.append(
            {
                "day": day,
                "true_wear": w_true,
                "true_bearing": b_true,
                "phde_wear": h.trend_deficit,
                "kalman_wear": k.wear,
                "phde_bearing": b_phde,
                "kalman_bearing": k.bearing,
            }
        )
        credible_k = not k.flagged and max(abs(k.ewma_intake), abs(k.ewma_discharge)) <= (
            kf.monitors["intake"].threshold
        )
        credible_p = not a.flagged and a.check.in_band
        for name, level, sd, cred in (
            ("phde", h.trend_deficit, h.trend_deficit_sd, credible_p),
            ("kalman", k.wear, k.wear_sd, credible_k),
        ):
            if rules[name].update(level, sd, cred) and first_alert[name] is None:
                first_alert[name] = day
                false_alert[name] = w_true < rules[name].threshold
        if day % cfg.assess_every == 0:
            beliefs = {"phde": bel, "kalman": DegradationBelief.from_estimate(k)}
            for name in ENGINES:
                b = beliefs[name]
                row: dict[str, Any] = {"day": day, "engine": name, "available": b is not None}
                if b is not None:
                    adv = advise.advise(day, day, 0.0, b)
                    res, open_only = score_assessment(
                        adv.rul_low_days,
                        adv.rul_high_days,
                        adv.horizon_days,
                        day,
                        event_day,
                        cfg.truth_days,
                    )
                    row.update(
                        low=adv.rul_low_days,
                        high=adv.rul_high_days,
                        result=res,
                        open_only=open_only,
                    )
                assess.append(row)
    return {
        "days": days,
        "assess": assess,
        "false_alert": false_alert,
        "first_alert": first_alert,
        "digest": measurement_digest(measurements),
    }


@dataclass
class A4Result:
    """Per-well tables, the summary and the run's settings."""

    daily: pd.DataFrame
    assessments: pd.DataFrame
    wells: pd.DataFrame
    summary: pd.DataFrame
    config: A4Config
    identity_ok: bool
    settings: dict[str, Any] = field(default_factory=dict)


def run_a4(cfg: A4Config, *, registered: bool = False) -> A4Result:
    """Run both arms on every well of ``cfg`` and summarise (registration sections 4-7)."""
    reserved = any(s >= 1000 for s in cfg.seeds())
    if reserved and not registered:
        raise ValueError("seeds >= 1000 run only as the registered A4 run (owner approval)")
    if registered and cfg != REGISTERED:
        raise ValueError("the registered run uses exactly the registered configuration")
    pr = priors()
    daily_rows, assess_rows, well_rows = [], [], []
    identity_ok = True
    for scenario in cfg.scenarios:
        for w in range(cfg.n_wells):
            args = well_args(scenario, w, cfg)
            event = true_event_day(args, cfg.truth_days)
            out = {arm: _run_arm(args, pr[arm], cfg, event) for arm in ARMS}
            same = out["O"]["digest"] == out["I"]["digest"]
            identity_ok &= same
            for arm in ARMS:
                o = out[arm]
                for r in o["days"]:
                    daily_rows.append({"scenario": scenario, "well": w, "arm": arm, **r})
                for r in o["assess"]:
                    assess_rows.append({"scenario": scenario, "well": w, "arm": arm, **r})
                for eng in ENGINES:
                    well_rows.append(
                        {
                            "scenario": scenario,
                            "well": w,
                            "seed": args["seed"],
                            "arm": arm,
                            "engine": eng,
                            "event_day": event,
                            "censored": event is None,
                            "false_alert": bool(o["false_alert"][eng]),
                            "first_alert_day": o["first_alert"][eng],
                            "measurement_sha256": o["digest"],
                            "identical_measurements": same,
                        }
                    )
    daily = pd.DataFrame(daily_rows)
    assessments = pd.DataFrame(assess_rows)
    wells = pd.DataFrame(well_rows)
    summary = summarise(daily, assessments, wells, cfg) if identity_ok else pd.DataFrame()
    return A4Result(
        daily,
        assessments,
        wells,
        summary,
        cfg,
        identity_ok,
        settings={
            "rul_interval": RUL_INTERVAL,
            "wear_alert_threshold": WearAlertRule().threshold,
            "wear_alert_persistence_days": WearAlertRule().persistence_days,
            "advisor_horizon_days": AdvisorConfig().horizon_days,
        },
    )


# ----------------------------------------------------------------- statistics


def _well_mae(d: pd.DataFrame, eng: str, kind: str, wells: list[int]) -> dict[str, Any]:
    """Per-well MAE on paired days, and the day counts of registration section 6.4."""
    true = f"true_{kind}"
    est = f"{eng}_{kind}"
    # Only observed (well, day) rows: a pivot with dropna=False would add every well x day
    # combination, including days after a well's first failure (erratum D-38).
    piv = d.set_index(["well", "day", "arm"])[[est, true]].unstack("arm")
    counts: dict[str, Any] = {"eligible_days": int(len(piv))}
    for arm in ARMS:
        avail = piv[(est, arm)].notna()
        counts[f"available_days_{arm}"] = int(avail.sum())
        counts[f"missing_days_{arm}"] = int((~avail).sum())
    paired = piv[(est, "O")].notna() & piv[(est, "I")].notna()
    counts["paired_days"] = int(paired.sum())
    p = piv[paired]
    per = {}
    for arm in ARMS:
        err = (p[(est, arm)] - p[(true, arm)]).abs()
        per[arm] = err.groupby(level="well").mean().reindex(wells)
    return {"counts": counts, "per_well": per}


def _boot_ci(values: np.ndarray) -> tuple[float | None, float | None, int]:
    v = values[np.isfinite(values)]
    if v.size == 0:
        return None, None, 0
    lo, hi = np.percentile(v, [2.5, 97.5])
    return float(lo), float(hi), int(v.size)


def summarise(
    daily: pd.DataFrame, assessments: pd.DataFrame, wells: pd.DataFrame, cfg: A4Config
) -> pd.DataFrame:
    """One row per scenario x engine x metric with both arms, the difference and intervals."""
    rows: list[dict[str, Any]] = []
    ids = list(range(cfg.n_wells))
    for si, scenario in enumerate(cfg.scenarios):
        for ei, eng in enumerate(ENGINES):
            rng = np.random.default_rng([cfg.boot_seed, si, ei])
            idx = rng.integers(0, cfg.n_wells, size=(cfg.n_boot, cfg.n_wells))
            d = daily[daily.scenario == scenario]
            base = {"scenario": scenario, "engine": eng}
            # M1, M2: unweighted mean over wells of per-well MAE on paired days
            for metric, kind, dd in (
                ("M1 wear MAE", "wear", d),
                ("M2 bearing MAE after onset", "bearing", d[d.true_bearing > 0]),
            ):
                if dd.empty:
                    rows.append({**base, "metric": metric, "na_reason": "no eligible day"})
                    continue
                r = _well_mae(dd, eng, kind, ids)
                o = r["per_well"]["O"].to_numpy(dtype=float)
                i = r["per_well"]["I"].to_numpy(dtype=float)
                n_w = int(np.isfinite(o).sum())
                if n_w == 0:
                    rows.append(
                        {
                            **base,
                            "metric": metric,
                            **r["counts"],
                            "wells_paired": 0,
                            "na_reason": "no paired day in any well",
                        }
                    )
                    continue

                def stat(a: np.ndarray, ix: np.ndarray | None = None) -> float:
                    x = a if ix is None else a[ix]
                    x = x[np.isfinite(x)]
                    return float(x.mean()) if x.size else float("nan")

                bo = np.array([stat(o, j) for j in idx])
                bi = np.array([stat(i, j) for j in idx])
                bd = np.array([stat(i - o, j) for j in idx])
                rows.append(
                    {
                        **base,
                        "metric": metric,
                        **r["counts"],
                        "wells_paired": n_w,
                        **_cell(stat(o), bo, stat(i), bi, stat(i - o), bd),
                    }
                )
            # M3: false wear alerts (wells)
            wv = wells[(wells.scenario == scenario) & (wells.engine == eng)]
            fo = wv[wv.arm == "O"].sort_values("well").false_alert.to_numpy(dtype=float)
            fi = wv[wv.arm == "I"].sort_values("well").false_alert.to_numpy(dtype=float)
            rows.append(
                {
                    **base,
                    "metric": "M3 false wear alerts (wells)",
                    "wells": cfg.n_wells,
                    **_cell(
                        fo.sum(),
                        np.array([fo[j].sum() for j in idx]),
                        fi.sum(),
                        np.array([fi[j].sum() for j in idx]),
                        fi.sum() - fo.sum(),
                        np.array([fi[j].sum() - fo[j].sum() for j in idx]),
                    ),
                }
            )
            # M4: RUL interval coverage
            a = assessments[(assessments.scenario == scenario) & (assessments.engine == eng)]
            rows.append(
                {
                    **base,
                    "metric": "M4 RUL 80 % PI coverage",
                    "censored_wells": int(wv[wv.arm == "O"].censored.sum()),
                    **_coverage(a, idx, cfg.n_wells),
                }
            )
    return pd.DataFrame(rows)


def _cell(
    vo: float,
    bo: np.ndarray,
    vi: float,
    bi: np.ndarray,
    vd: float,
    bd: np.ndarray,
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, v, b in (("O", vo, bo), ("I", vi, bi), ("diff", vd, bd)):
        lo, hi, n = _boot_ci(np.asarray(b, dtype=float))
        out[f"value_{key}"] = None if not np.isfinite(v) else float(v)
        out[f"ci_low_{key}"], out[f"ci_high_{key}"], out[f"boot_n_{key}"] = lo, hi, n
    return out


def _coverage(a: pd.DataFrame, idx: np.ndarray, n_wells: int) -> dict[str, Any]:
    counts: dict[str, Any] = {}
    cov_w: dict[str, np.ndarray] = {}
    scor_w: dict[str, np.ndarray] = {}
    for arm in ARMS:
        x = a[a.arm == arm]
        avail = x[x.available]
        scorable = avail[avail.result != "unscorable"]
        counts |= {
            f"due_{arm}": len(x),
            f"available_{arm}": len(avail),
            f"missing_{arm}": int((~x.available).sum()),
            f"scorable_{arm}": len(scorable),
            f"unscorable_{arm}": int((avail.result == "unscorable").sum()),
            f"covered_open_only_{arm}": int(
                (avail.open_only.fillna(False).astype(bool) & (avail.result == "covered")).sum()
            ),
        }
        g = scorable.groupby("well")
        cov_w[arm] = (
            g.result.apply(lambda r: (r == "covered").sum())
            .reindex(range(n_wells), fill_value=0)
            .to_numpy(dtype=float)
        )
        scor_w[arm] = g.size().reindex(range(n_wells), fill_value=0).to_numpy(dtype=float)
    # jointly scorable assessments (same well and day, scorable in both arms)
    ok = a[a.available & a.result.isin(["covered", "miss"])]
    res = {arm: ok[ok.arm == arm].set_index(["well", "day"]).result for arm in ARMS}
    joint = pd.concat(res, axis=1, join="inner")
    counts["jointly_scorable"] = len(joint)
    jw = joint.index.get_level_values("well")
    jc = {
        arm: (joint[arm] == "covered")
        .groupby(jw)
        .sum()
        .reindex(range(n_wells), fill_value=0)
        .to_numpy(dtype=float)
        for arm in ARMS
    }
    jn = joint.groupby(jw).size().reindex(range(n_wells), fill_value=0).to_numpy(dtype=float)

    def ratio(c: np.ndarray, n: np.ndarray, ix: np.ndarray | None = None) -> float:
        cc, nn = (c, n) if ix is None else (c[ix], n[ix])
        return float(cc.sum() / nn.sum()) if nn.sum() > 0 else float("nan")

    out = _cell(
        ratio(cov_w["O"], scor_w["O"]),
        np.array([ratio(cov_w["O"], scor_w["O"], j) for j in idx]),
        ratio(cov_w["I"], scor_w["I"]),
        np.array([ratio(cov_w["I"], scor_w["I"], j) for j in idx]),
        ratio(jc["I"], jn) - ratio(jc["O"], jn),
        np.array([ratio(jc["I"], jn, j) - ratio(jc["O"], jn, j) for j in idx]),
    )
    out["joint_coverage_O"] = None if jn.sum() == 0 else ratio(jc["O"], jn)
    out["joint_coverage_I"] = None if jn.sum() == 0 else ratio(jc["I"], jn)
    if counts["scorable_O"] == 0 and counts["scorable_I"] == 0:
        out["na_reason"] = "no scorable assessment"
    return counts | out


# ---------------------------------------------------------------- outputs


def _git(*cmd: str) -> str:
    try:
        return subprocess.run(
            ["git", *cmd], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def environment() -> dict[str, Any]:
    """Software environment for the manifest (registration section 8)."""
    pkgs = sorted(f"{d.metadata['Name']}=={d.version}" for d in metadata.distributions())
    ver = {}
    for name in ("numpy", "pandas", "pumpguard-ai", "pumpguard"):
        try:
            ver[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            continue
    # The imported code's own version; install metadata can lag behind an editable install.
    from pumpguard._version import __version__

    ver["pumpguard (imported)"] = __version__
    return {
        "python": sys.version,
        "platform": platform.platform(),
        "versions": ver,
        "installed_packages_sha256": hashlib.sha256("\n".join(pkgs).encode()).hexdigest(),
    }


def check_can_run_registered(out_dir: Path) -> str:
    """Refuse the registered run on a dirty tree or into an existing result folder."""
    if _git("status", "--porcelain"):
        raise ValueError("the registered A4 run needs a clean git working tree")
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValueError(f"{out_dir} already holds files; the registered run writes once")
    commit = _git("rev-parse", "HEAD")
    if not commit:
        raise ValueError("cannot record the git commit")
    return commit


def write_a4(
    result: A4Result, out_dir: str | Path, *, command: str, started: str, commit: str
) -> dict[str, Path]:
    """Write JSON, Markdown, CSVs and a manifest with SHA-256 values."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    summary = json.loads(result.summary.to_json(orient="records")) if len(result.summary) else []
    doc = {
        "synthetic": True,
        "disclaimer": DISCLAIMER,
        "identity_ok": result.identity_ok,
        "config": asdict(result.config),
        "settings": result.settings,
        "priors": {k: asdict(v) for k, v in priors().items()},
        "summary": summary,
    }
    paths = {
        "json": out / "a4_results.json",
        "markdown": out / "a4_results.md",
        "wells": out / "a4_wells.csv",
        "assessments": out / "a4_assessments.csv",
    }
    # Daily table: one gzip per scenario so each committed file stays under the
    # repository's 1 MB limit; mtime=0 keeps the bytes (and hashes) reproducible.
    (out / "daily").mkdir(exist_ok=True)
    for scenario, part in result.daily.groupby("scenario", sort=False):
        paths[f"daily_{scenario}"] = out / "daily" / f"a4_daily_{scenario}.csv.gz"
        raw = part.to_csv(index=False).encode("utf-8")
        with (
            paths[f"daily_{scenario}"].open("wb") as fh,
            gzip.GzipFile(filename="", mode="wb", fileobj=fh, mtime=0) as gz,
        ):
            gz.write(raw)
    paths["json"].write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    paths["markdown"].write_text(to_markdown(result), encoding="utf-8")
    result.wells.to_csv(paths["wells"], index=False)
    result.assessments.to_csv(paths["assessments"], index=False)
    manifest = {
        "commit": commit,
        "command": command,
        "started_utc": started,
        "finished_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "config": asdict(result.config),
        "environment": environment(),
        "files": {
            p.relative_to(out).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in paths.values()
        },
    }
    paths["manifest"] = out / "a4_manifest.json"
    paths["manifest"].write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return paths


def _f(v: Any, scale: float = 1.0, d: int = 3) -> str:
    return (
        "n/a"
        if v is None or (isinstance(v, float) and not np.isfinite(v))
        else f"{scale * v:.{d}f}"
    )


def to_markdown(result: A4Result) -> str:
    cfg = result.config
    lines = [
        "# A4: oracle prior (O) vs independent prior (I), synthetic",
        "",
        f"> {DISCLAIMER}",
        "",
        f"{cfg.n_wells} wells per scenario, {cfg.days} days, seeds {cfg.case_seed_base}+ "
        f"(cases) and {cfg.fleet_seed_base}+ (fleet). Measurement identity across arms: "
        f"{'PASS' if result.identity_ok else 'FAIL (run void)'}. Intervals: 95 % percentile "
        f"bootstrap over wells ({cfg.n_boot} resamples, seed {cfg.boot_seed}), descriptive; no "
        "tests.",
        "",
        "| scenario | engine | metric | O [95 % CI] | I [95 % CI] | I − O [95 % CI] | note |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in result.summary.to_dict(orient="records"):
        sc = 100.0 if r["metric"].startswith("M1") else 1.0
        dd = 0 if r["metric"].startswith("M3") else 3
        cell = {
            k: f"{_f(r.get(f'value_{k}'), sc, dd)} [{_f(r.get(f'ci_low_{k}'), sc, dd)}, "
            f"{_f(r.get(f'ci_high_{k}'), sc, dd)}]"
            for k in ("O", "I", "diff")
        }
        note = r.get("na_reason") or ""
        lines.append(
            f"| {r['scenario']} | {r['engine']} | {r['metric']} | {cell['O']} | "
            f"{cell['I']} | {cell['diff']} | {note if isinstance(note, str) else ''} |"
        )
    lines += [
        "",
        "M1 in percentage points of head; M2 on the 0-1 severity scale; counts of "
        "eligible, available, missing and paired days and of due, scorable and unscorable "
        "assessments are in `a4_results.json`.",
        "",
    ]
    return "\n".join(lines)
