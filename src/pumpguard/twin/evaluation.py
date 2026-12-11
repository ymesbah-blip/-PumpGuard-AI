"""Compare maintenance policies over a simulated fleet, honestly.

Every policy runs on the same units (same pump lives, same sensor noise), so the
comparison is **paired**: for each unit we take the cost difference between the twin
and another policy, then bootstrap over units for a 95 % interval.

The "best fixed schedule" is picked *after* seeing the results (the interval with the
lowest mean cost). That flatters the calendar on purpose: a real site would have to
guess the interval in advance. If the twin only beats a badly chosen calendar, the
report says so.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .a4_prior import A4_INDEPENDENT_PRIOR
from .plant import FleetPrior
from .simulation import DISCLAIMER, Policy, TwinScenario, run_unit

__all__ = ["MISMATCHED_PRIOR", "PolicyComparison", "evaluate_policies", "write_comparison"]

#: A twin that is too optimistic: it believes bearing defects start later and grow
#: slower than they really do, and that stages wear more slowly.
MISMATCHED_PRIOR = FleetPrior(
    wear_rate_range=(0.00005, 0.00025),
    onset_mean_days=1000.0,
    growth_range=(0.008, 0.025),
)

DEFAULT_INTERVALS = (120, 180, 270, 365, 540)


@dataclass(frozen=True)
class PolicyComparison:
    """Per-unit costs of each policy and the paired comparison against the twin."""

    costs: pd.DataFrame  # one row per (unit, policy)
    comparison: pd.DataFrame  # one row per policy vs twin
    best_fixed: str
    n_units: int
    days: int
    twin_prior_matches: bool = False
    #: "oracle" (the simulator's own prior, passed explicitly), "independent" (default, A4),
    #: "mismatched" (wrong on purpose) or "custom".
    twin_prior: str = "independent"

    def to_dict(self) -> dict[str, Any]:
        return {
            "synthetic": True,
            "disclaimer": DISCLAIMER,
            "n_units": self.n_units,
            "days": self.days,
            "best_fixed_in_hindsight": self.best_fixed,
            "twin_prior_matches_truth": self.twin_prior_matches,
            "twin_prior": self.twin_prior,
            "comparison": self.comparison.to_dict(orient="records"),
        }

    def to_markdown(self) -> str:
        years = self.days / 365.0
        lines = [
            "# ESP digital twin: policy comparison (synthetic)",
            "",
            f"> {DISCLAIMER}",
            "",
            f"{self.n_units} simulated wells, {self.days} days each ({years:.1f} years). "
            "Costs are lost production against a new pump (including downtime) plus "
            "workover costs, in US dollars per well per year. Placeholder prices.",
            "",
            {
                "oracle": "The twin's fleet prior **is the simulator's own** (oracle, best case; "
                "research comparison only).",
                "independent": "The twin uses the **independent prior** (default since A4, "
                "D-35), not the simulator's own prior.",
                "mismatched": "The twin's fleet prior is **wrong on purpose** (too optimistic "
                "about bearings and wear), to see how much of the advantage survives.",
            }.get(self.twin_prior, "The twin uses a custom fleet prior."),
            "",
            "| policy | cost / well / year | failures / well / year | inspections / well / year "
            "| twin saves / well / year (95 % CI) | clear? |",
            "|---|---:|---:|---:|---:|:---:|",
        ]
        for row in self.comparison.itertuples():
            if row.policy == "twin":
                saving = "n/a"
                clear = ""
            else:
                saving = f"{row.saving_per_year:,.0f} [{row.ci_low:,.0f}, {row.ci_high:,.0f}]"
                clear = "yes" if row.ci_low > 0 else ("worse" if row.ci_high < 0 else "no")
            lines.append(
                f"| {row.policy} | {row.cost_per_year:,.0f} | {row.failures_per_year:.2f} | "
                f"{row.inspections_per_year:.2f} | {saving} | {clear} |"
            )
        lines += [
            "",
            f"Best fixed schedule in hindsight: **{self.best_fixed}** (chosen after seeing the "
            "results, which favours the calendar).",
            "",
            "`twin` uses PHDE as its condition engine (with hydraulic inspections); "
            "`twin_kalman` uses the Kalman benchmark (no inspection findings).",
            "",
            '"Clear" means the whole 95 % interval of the paired saving is above zero. '
            "Edge effects: wells are cut off at the end of the horizon whatever state their "
            "pump is in, which affects all policies.",
        ]
        return "\n".join(lines) + "\n"


def _bootstrap_ci(x: np.ndarray, n_boot: int, seed: int) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, x.size, size=(n_boot, x.size))
    means = x[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi)


def evaluate_policies(
    base: TwinScenario | None = None,
    n_units: int = 30,
    days: int = 1095,
    intervals: Sequence[int] = DEFAULT_INTERVALS,
    n_boot: int = 2000,
    seed: int = 0,
    twin_prior: FleetPrior | None = None,
) -> PolicyComparison:
    """Run every policy on ``n_units`` random wells drawn from the fleet prior.

    Unit lives are drawn from ``base.prior`` (``first_life`` and drifts of ``base`` are
    ignored so that every unit is a fresh random well). ``twin_prior`` makes the twin
    believe a different fleet prior than the one the wells are drawn from.
    """
    if n_units < 2:
        raise ValueError("n_units must be >= 2 for a confidence interval")
    base = base or TwinScenario()
    policies = [Policy("twin"), Policy("twin_kalman"), Policy("run_to_failure")] + [
        Policy("fixed", int(t)) for t in intervals
    ]
    rows: list[dict[str, Any]] = []
    for unit in range(n_units):
        sc = replace(
            base,
            days=days,
            seed=seed,
            unit=unit,
            first_life=None,
            drifts=(),
            twin_prior=twin_prior if twin_prior is not None else base.twin_prior,
        )
        for pol in policies:
            r = run_unit(sc, pol)
            rows.append({"unit": unit, **r.summary()})
    costs = pd.DataFrame(rows)
    years = days / 365.0
    wide = costs.pivot(index="unit", columns="policy", values="total_cost_usd")
    fails = costs.pivot(index="unit", columns="policy", values="failures")
    fixed_names = [p.name for p in policies if p.kind == "fixed"]
    inspections = costs.pivot(index="unit", columns="policy", values="inspections")
    best_fixed = str(wide[fixed_names].mean().idxmin())

    out = []
    for name in [p.name for p in policies]:
        diff = (wide[name] - wide["twin"]).to_numpy() / years
        lo, hi = _bootstrap_ci(diff, n_boot, seed) if name != "twin" else (0.0, 0.0)
        out.append(
            {
                "policy": name,
                "cost_per_year": float(wide[name].mean() / years),
                "failures_per_year": float(fails[name].mean() / years),
                "inspections_per_year": float(inspections[name].mean() / years),
                "saving_per_year": float(diff.mean()),
                "ci_low": lo,
                "ci_high": hi,
            }
        )
    comparison = pd.DataFrame(out)
    order = ["twin", "twin_kalman", "run_to_failure", best_fixed] + [
        n for n in fixed_names if n != best_fixed
    ]
    comparison = comparison.set_index("policy").loc[order].reset_index()
    assumed = twin_prior if twin_prior is not None else base.twin_prior
    label = (
        "oracle"
        if assumed == base.prior
        else "independent"
        if assumed == A4_INDEPENDENT_PRIOR
        else "mismatched"
        if assumed == MISMATCHED_PRIOR
        else "custom"
    )
    return PolicyComparison(
        costs, comparison, best_fixed, n_units, days, assumed == base.prior, label
    )


def write_comparison(result: PolicyComparison, out_dir: str | Path) -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {
        "report": out / "twin_policy_report.md",
        "json": out / "twin_policy_results.json",
        "costs": out / "twin_policy_costs.csv",
    }
    paths["report"].write_text(result.to_markdown(), encoding="utf-8")
    paths["json"].write_text(json.dumps(result.to_dict(), indent=2) + "\n", encoding="utf-8")
    result.costs.to_csv(paths["costs"], index=False)
    return paths
