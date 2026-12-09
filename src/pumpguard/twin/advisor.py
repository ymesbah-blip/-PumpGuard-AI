"""When does pulling the ESP pay for itself?

The advisor answers with the classic **renewal-reward** argument. One pump life is a
cycle: it costs the production lost to wear while it runs, plus one workover at the
end (cheap if planned, expensive after a failure in the hole). The best moment to
pull is the one that minimises the expected **cost per day of cycle**:

.. math::

    \\text{rate}(k) = \\frac{C_\\text{so far} + E[\\text{future cost if pulled in } k
    \\text{ days}]}{\\text{age} + E[\\text{days until pulled or failed} + \\text{downtime}]}

Expectations come from sampling the twin's current belief (Kalman means and
uncertainties) forward in time: stage wear grows at its estimated rate, bearing damage
grows exponentially, and a bearing that has not started to fail yet may start any day
at the fleet's onset rate. When the best ``k`` is within the rig lead time, the
advisor recommends a workover now.

Costs and the fleet prior are placeholders. The advisor recommends; an operator decides.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .economics import Economics
from .estimator import TwinEstimate
from .plant import FleetPrior, ProductionTable

__all__ = ["Advice", "AdvisorConfig", "WorkoverAdvisor"]


@dataclass(frozen=True)
class AdvisorConfig:
    """Look-ahead horizon, sample count and how much notice the rig needs."""

    horizon_days: int = 365
    n_particles: int = 300
    rig_lead_days: int = 3
    seed: int = 0

    def __post_init__(self) -> None:
        if self.horizon_days < 30:
            raise ValueError("horizon_days must be >= 30")
        if self.n_particles < 50:
            raise ValueError("n_particles must be >= 50")
        if self.rig_lead_days < 0:
            raise ValueError("rig_lead_days must be >= 0")


@dataclass(frozen=True)
class Advice:
    """The advisor's view on one day (JSON-friendly)."""

    day: int
    age_days: int
    best_pull_in_days: int
    recommend_workover: bool
    rate_if_pulled_now_usd_day: float
    rate_at_best_usd_day: float
    rate_run_to_failure_usd_day: float
    failure_prob_30d: float
    failure_prob_horizon: float
    median_days_to_failure: float | None
    reason: str


class WorkoverAdvisor:
    """Expected cost-rate minimisation over a sampled future."""

    def __init__(
        self,
        table: ProductionTable,
        economics: Economics,
        prior: FleetPrior,
        config: AdvisorConfig | None = None,
    ) -> None:
        self.table, self.econ, self.prior = table, economics, prior
        self.config = config or AdvisorConfig()

    def sample_futures(
        self, est: TwinEstimate, rng: np.random.Generator
    ) -> tuple[np.ndarray, np.ndarray]:
        """Lost value per day ``(n, H+1)`` and failure day per particle ``(n,)``.

        The failure day is ``H + 1`` when no failure happens within the horizon.
        """
        n, horizon = self.config.n_particles, self.config.horizon_days
        d = np.arange(horizon + 1, dtype=np.float64)

        w0 = np.maximum(rng.normal(est.wear, est.wear_sd, n), 0.0)
        r = np.maximum(rng.normal(est.wear_rate_per_day, est.wear_rate_sd, n), 0.0)
        wear = w0[:, None] + r[:, None] * d[None, :]
        flow = self.table.flow_at(wear)
        lost = (self.table.new_flow_bpd - flow) * self.econ.net_usd_per_liquid_bbl

        b0 = np.maximum(rng.normal(est.bearing, est.bearing_sd, n), 0.0)
        lam = np.clip(
            rng.normal(est.bearing_growth_per_day, max(est.bearing_growth_sd, 1e-4), n),
            1e-4,
            0.2,
        )
        started = b0 >= 0.5 * self.prior.initial_severity
        onset = np.where(started, 0.0, rng.exponential(self.prior.onset_mean_days, n))
        start_level = np.where(started, np.maximum(b0, 1e-6), self.prior.initial_severity)
        t_since = d[None, :] - onset[:, None]
        with np.errstate(over="ignore"):
            bearing = np.where(
                t_since >= 0, start_level[:, None] * np.exp(lam[:, None] * t_since), 0.0
            )

        failed = (bearing >= self.prior.failure_severity) | (flow < self.table.underload_bpd)
        first = np.where(failed.any(axis=1), failed.argmax(axis=1), horizon + 1)
        return lost, first

    def advise(self, day: int, age_days: int, cost_so_far_usd: float, est: TwinEstimate) -> Advice:
        cfg = self.config
        rng = np.random.default_rng([cfg.seed, day, 17])
        lost, fail_day = self.sample_futures(est, rng)
        horizon = cfg.horizon_days

        cum = np.concatenate([np.zeros((lost.shape[0], 1)), np.cumsum(lost, axis=1)], axis=1)
        k = np.arange(horizon + 1)
        q_new = self.table.new_flow_bpd
        c_plan = self.econ.intervention_cost_usd(False, q_new)
        c_fail = self.econ.intervention_cost_usd(True, q_new)
        d_plan = self.econ.downtime_days(False)
        d_fail = self.econ.downtime_days(True)

        fails_first = fail_day[:, None] <= k[None, :]  # (n, H+1)
        stop = np.where(fails_first, fail_day[:, None], k[None, :])
        run_cost = np.take_along_axis(cum, np.minimum(stop, horizon + 1), axis=1)
        cost = run_cost + np.where(fails_first, c_fail, c_plan)
        length = stop + np.where(fails_first, d_fail, d_plan)
        rate = (cost_so_far_usd + cost.mean(axis=0)) / (age_days + length.mean(axis=0))

        best = int(np.argmin(rate))
        recommend = best <= cfg.rig_lead_days
        p30 = float(np.mean(fail_day <= 30))
        p_h = float(np.mean(fail_day <= horizon))
        failing = fail_day[fail_day <= horizon]
        median = float(np.median(fail_day)) if failing.size * 2 >= fail_day.size else None

        if recommend:
            reason = (
                f"pulling now minimises the expected cost per day "
                f"(${rate[best]:,.0f}/day vs ${rate[-1]:,.0f}/day if run to failure); "
                f"failure risk in 30 days {p30:.0%}"
            )
        else:
            reason = f"keep running; best time to pull is in about {best} days"
        return Advice(
            day=day,
            age_days=age_days,
            best_pull_in_days=best,
            recommend_workover=recommend,
            rate_if_pulled_now_usd_day=float(rate[0]),
            rate_at_best_usd_day=float(rate[best]),
            rate_run_to_failure_usd_day=float(rate[-1]),
            failure_prob_30d=p30,
            failure_prob_horizon=p_h,
            median_days_to_failure=median,
            reason=reason,
        )
