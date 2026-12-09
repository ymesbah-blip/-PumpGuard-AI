"""Placeholder economics for the ESP digital twin.

Every number here is an **invented placeholder** chosen to make the trade-off visible,
not a market price or an operator's cost. Replace them with your own before drawing
any conclusion.
"""

from __future__ import annotations

from dataclasses import dataclass

from .._validation import require_positive

__all__ = ["Economics"]


@dataclass(frozen=True)
class Economics:
    """Costs and values used by the maintenance advisor (US dollars).

    Attributes:
        oil_price_usd_bbl: oil price, $/bbl (placeholder).
        lifting_cost_usd_bbl: variable cost per barrel of oil produced (placeholder).
        water_cut: water fraction of the produced liquid, 0 <= wc < 1.
        planned_workover_usd: rig + crew + new ESP for a planned pull (placeholder).
        failure_extra_usd: extra cost when the ESP fails in the hole (fishing, damage).
        planned_downtime_days: days without production for a planned pull.
        failure_downtime_days: days without production after a failure (rig wait).
        inspection_usd: hydraulic inspection without pulling the pump: a well test
            with calibrated reference gauges and a step-rate test (placeholder).
        inspection_downtime_days: production lost to the test (well shut in).
    """

    oil_price_usd_bbl: float = 70.0
    lifting_cost_usd_bbl: float = 15.0
    water_cut: float = 0.5
    planned_workover_usd: float = 150_000.0
    failure_extra_usd: float = 100_000.0
    planned_downtime_days: float = 5.0
    failure_downtime_days: float = 20.0
    inspection_usd: float = 5_000.0
    inspection_downtime_days: float = 0.5

    def __post_init__(self) -> None:
        require_positive("oil_price_usd_bbl", self.oil_price_usd_bbl)
        if not 0 <= self.lifting_cost_usd_bbl < self.oil_price_usd_bbl:
            raise ValueError("lifting_cost_usd_bbl must be in [0, oil_price_usd_bbl)")
        if not 0 <= self.water_cut < 1:
            raise ValueError("water_cut must be in [0, 1)")
        require_positive("planned_workover_usd", self.planned_workover_usd)
        if self.failure_extra_usd < 0:
            raise ValueError("failure_extra_usd must be >= 0")
        require_positive("planned_downtime_days", self.planned_downtime_days)
        if self.failure_downtime_days < self.planned_downtime_days:
            raise ValueError("failure_downtime_days must be >= planned_downtime_days")
        if self.inspection_usd < 0 or not 0 <= self.inspection_downtime_days < 1:
            raise ValueError("need inspection_usd >= 0 and 0 <= inspection_downtime_days < 1")

    @property
    def net_usd_per_liquid_bbl(self) -> float:
        """Margin earned per barrel of total liquid lifted."""
        return (1.0 - self.water_cut) * (self.oil_price_usd_bbl - self.lifting_cost_usd_bbl)

    def value_usd(self, liquid_bbl: float) -> float:
        """Net value of ``liquid_bbl`` barrels of produced liquid."""
        return liquid_bbl * self.net_usd_per_liquid_bbl

    def intervention_cost_usd(self, failed: bool, new_rate_bpd: float) -> float:
        """Direct cost plus deferred production of one workover (planned or after failure)."""
        days = self.failure_downtime_days if failed else self.planned_downtime_days
        direct = self.planned_workover_usd + (self.failure_extra_usd if failed else 0.0)
        return direct + self.value_usd(new_rate_bpd * days)

    def downtime_days(self, failed: bool) -> float:
        return self.failure_downtime_days if failed else self.planned_downtime_days
