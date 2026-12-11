"""Independent recomputation of the archived A4 results from the raw output tables.

Written separately from the harness; it does not import pumpguard. It reads the archived
``daily/*.csv.gz``, ``a4_wells.csv`` and ``a4_assessments.csv``, recomputes the registered values,
intervals and counts (registration D-35, sections 6-7) and compares them with
``a4_results.json``. Nothing is re-simulated.

It also writes ``derived/day_counts_recomputed.csv``: the eligible, available, missing and paired
day counts of M1 and M2 counted directly from the daily table (see the README erratum).

Usage: python -I scripts/twin/a4_verify.py docs/results/twin-v0.6/a4
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ENGINES = ["phde", "kalman"]
SCORABLE = ("covered", "miss")


def _pct(values: np.ndarray) -> tuple[float, float]:
    v = values[np.isfinite(values)]
    if v.size == 0:
        return np.nan, np.nan
    lo, hi = np.percentile(v, [2.5, 97.5])
    return float(lo), float(hi)


def _same(mine: Any, reported: Any, tol: float = 1e-9) -> bool:
    missing_mine = mine is None or (isinstance(mine, float) and np.isnan(mine))
    missing_rep = reported is None or (isinstance(reported, float) and np.isnan(reported))
    if missing_mine or missing_rep:
        return missing_mine and missing_rep
    return abs(float(mine) - float(reported)) <= tol


def score(low: float, high: float, t_obs: float | None, c: float, horizon: float) -> str:
    """Registration 6.2 scoring table."""
    lo = horizon if pd.isna(low) else low
    if t_obs is not None:
        if t_obs < lo:
            return "miss"
        if pd.isna(high):
            return "covered"
        return "covered" if t_obs <= high else "miss"
    if not pd.isna(high):
        return "miss" if high <= c else "unscorable"
    return "covered" if lo <= c else "unscorable"


def verify(root: Path) -> tuple[list[str], pd.DataFrame, int]:
    res = json.loads((root / "a4_results.json").read_text())
    cfg, horizon = res["config"], float(res["settings"]["advisor_horizon_days"])
    n, summary = cfg["n_wells"], pd.DataFrame(res["summary"])
    problems: list[str] = []
    manifest = json.loads((root / "a4_manifest.json").read_text())
    for name, digest in manifest["files"].items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            problems.append(f"hash mismatch: {name}")
    daily = pd.concat(pd.read_csv(p) for p in sorted((root / "daily").glob("*.csv.gz")))
    wells = pd.read_csv(root / "a4_wells.csv")
    asm = pd.read_csv(root / "a4_assessments.csv")

    digests = wells.pivot_table(
        index=["scenario", "well", "engine"],
        columns="arm",
        values="measurement_sha256",
        aggfunc="first",
    )
    if not (digests["O"] == digests["I"]).all():
        problems.append("measurement identity")

    count_rows, checked = [], 0
    for si, sc in enumerate(cfg["scenarios"]):
        events = wells[wells.scenario == sc].groupby("well")["event_day"].first()
        for ei, eng in enumerate(ENGINES):
            rng = np.random.default_rng([cfg["boot_seed"], si, ei])
            idx = rng.integers(0, n, size=(cfg["n_boot"], n))
            cell = summary[(summary.scenario == sc) & (summary.engine == eng)]
            d = daily[daily.scenario == sc]
            for kind, metric in (("wear", "M1"), ("bearing", "M2")):
                row = cell[cell.metric.str.startswith(metric)].iloc[0]
                dd = d[d.true_bearing > 0] if kind == "bearing" else d
                if dd.empty:
                    if row["na_reason"] != "no eligible day":
                        problems.append(f"{sc} {eng} {metric}: n/a reason")
                    continue
                est = f"{eng}_{kind}"
                o = dd[dd.arm == "O"].set_index(["well", "day"])
                i = dd[dd.arm == "I"].set_index(["well", "day"])
                pair = o[est].notna() & i[est].notna()
                count_rows.append(
                    {
                        "scenario": sc,
                        "engine": eng,
                        "metric": row["metric"],
                        "eligible_days": len(o),
                        "available_days_O": int(o[est].notna().sum()),
                        "missing_days_O": int(o[est].isna().sum()),
                        "available_days_I": int(i[est].notna().sum()),
                        "missing_days_I": int(i[est].isna().sum()),
                        "paired_days": int(pair.sum()),
                        "reported_eligible_days": int(row["eligible_days"]),
                        "reported_missing_days_O": int(row["missing_days_O"]),
                        "reported_missing_days_I": int(row["missing_days_I"]),
                    }
                )
                if int(pair.sum()) != row["paired_days"]:
                    problems.append(f"{sc} {eng} {metric}: paired days")
                if len(o) != row["eligible_days"]:
                    problems.append(
                        f"{sc} {eng} {metric}: eligible days reported {int(row['eligible_days'])}, "
                        f"counted {len(o)}"
                    )
                err = {
                    a: (f[est] - f[f"true_{kind}"]).abs()[pair].groupby(level="well").mean()
                    for a, f in (("O", o), ("I", i))
                }
                per = {a: err[a].reindex(range(n)).to_numpy() for a in ("O", "I")}
                per["diff"] = per["I"] - per["O"]
                for k, arr in per.items():
                    boots = np.array(
                        [
                            np.nanmean(arr[ix]) if np.isfinite(arr[ix]).any() else np.nan
                            for ix in idx
                        ]
                    )
                    lo, hi = _pct(boots)
                    for name, mine in (
                        (f"value_{k}", np.nanmean(arr)),
                        (f"ci_low_{k}", lo),
                        (f"ci_high_{k}", hi),
                    ):
                        if not _same(mine, row[name]):
                            problems.append(f"{sc} {eng} {metric} {name}: {mine} vs {row[name]}")
                checked += 1

            row = cell[cell.metric.str.startswith("M3")].iloc[0]
            ww = wells[(wells.scenario == sc) & (wells.engine == eng)]
            for arm in ("O", "I"):
                if int(ww[ww.arm == arm].false_alert.sum()) != row[f"value_{arm}"]:
                    problems.append(f"{sc} {eng} M3 {arm}")
            checked += 1

            row = cell[cell.metric.str.startswith("M4")].iloc[0]
            a = asm[(asm.scenario == sc) & (asm.engine == eng) & asm.available.astype(bool)].copy()
            a["mine"] = [
                score(
                    r.low,
                    r.high,
                    None if pd.isna(events[r.well]) else float(events[r.well] - r.day),
                    float(cfg["truth_days"] - r.day),
                    horizon,
                )
                for r in a.itertuples()
            ]
            if (a.mine != a.result).any():
                problems.append(f"{sc} {eng} M4 rescoring")
            if int(events.isna().sum()) != row["censored_wells"]:
                problems.append(f"{sc} {eng} M4 censored wells")
            for arm in ("O", "I"):
                s = a[(a.arm == arm) & a.mine.isin(SCORABLE)]
                cov = (s.mine == "covered").groupby(s.well).sum().reindex(range(n), fill_value=0)
                tot = s.groupby("well").size().reindex(range(n), fill_value=0)
                c, t = cov.to_numpy(), tot.to_numpy()
                lo, hi = _pct(
                    np.array([c[ix].sum() / t[ix].sum() if t[ix].sum() else np.nan for ix in idx])
                )
                for name, mine in (
                    (f"value_{arm}", c.sum() / t.sum()),
                    (f"ci_low_{arm}", lo),
                    (f"ci_high_{arm}", hi),
                ):
                    if not _same(mine, row[name]):
                        problems.append(f"{sc} {eng} M4 {name}")
            po = a[a.arm == "O"].set_index(["well", "day"]).mine
            pi = a[a.arm == "I"].set_index(["well", "day"]).mine
            keys = [
                k
                for k in po.index.intersection(pi.index)
                if po[k] in SCORABLE and pi[k] in SCORABLE
            ]
            if len(keys) != row["jointly_scorable"]:
                problems.append(f"{sc} {eng} M4 jointly scorable")
            w_ = np.array([k[0] for k in keys])
            nn = np.bincount(w_, minlength=n)
            xo = np.bincount(w_, weights=[po[k] == "covered" for k in keys], minlength=n)
            xi = np.bincount(w_, weights=[pi[k] == "covered" for k in keys], minlength=n)
            boots = np.array(
                [
                    (xi[ix].sum() - xo[ix].sum()) / nn[ix].sum() if nn[ix].sum() else np.nan
                    for ix in idx
                ]
            )
            lo, hi = _pct(boots)
            for name, mine in (
                ("value_diff", (xi.sum() - xo.sum()) / nn.sum()),
                ("ci_low_diff", lo),
                ("ci_high_diff", hi),
            ):
                if not _same(mine, row[name]):
                    problems.append(f"{sc} {eng} M4 {name}")
            checked += 1
    return problems, pd.DataFrame(count_rows), checked


def main(folder: str) -> None:
    root = Path(folder)
    problems, counts, checked = verify(root)
    (root / "derived").mkdir(exist_ok=True)
    counts.to_csv(root / "derived" / "day_counts_recomputed.csv", index=False)
    print(f"cells checked: {checked}; discrepancies: {len(problems)}")
    for p in problems:
        print(" ", p)
    print(counts.to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "docs/results/twin-v0.6/a4")
