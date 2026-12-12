"""The labelled A-orc research arm's engine site, built from truth (registration 6.1).

A-orc is a **partial model oracle**: it receives the true as-installed pump curve but not the
day-varying well and density.

This is the only bridge from synthetic truth to an engine input, and it is used only for
the oracle arm. The frozen engines take one :class:`~pumpguard.twin.plant.EspSite` at
construction and cannot accept day-varying site parameters, so A-orc uses the true
as-installed curve with the **day-0** well (reservoir pressure, productivity, friction)
and the **day-0** density. That limitation is recorded in PC-G1. No engine code changes.
"""

from __future__ import annotations

from dataclasses import replace

from ..hydraulics import PumpCurve, WellSystem
from ..twin.plant import EspSite
from .model import N_REF_RPM, nominal_well_parameters
from .truthgen import GenerationConfig, TruthParams, well_on_day

__all__ = ["ORACLE_LIMITATION", "oracle_site"]

ORACLE_LIMITATION = (
    "A-orc is a partial model oracle. The frozen engines take a single site at construction. "
    "A-orc therefore uses the true "
    "as-installed curve with the day-0 well and the day-0 density; later depletion and "
    "density changes are not given to the oracle arm."
)


def oracle_site(params: TruthParams, cfg: GenerationConfig | None = None) -> EspSite:
    """EspSite with the as-installed pump curve and the true day-0 well."""
    cfg = cfg or GenerationConfig()
    base = EspSite()
    pump = base.pump
    k_q, k_h = 1.0 + params.a_q, 1.0 + params.a_h
    inst = PumpCurve(
        flow_m3_s=tuple(q * k_q for q in pump.flow_m3_s),
        head_m_per_stage=tuple(h * k_h for h in pump.head_m_per_stage),
        reference_speed_rpm=pump.reference_speed_rpm,
        n_stages=pump.n_stages,
        degree=pump.degree,
        bep_flow_m3_s=None if pump.bep_flow_m3_s is None else pump.bep_flow_m3_s * k_q,
        operating_range_m3_s=None
        if pump.operating_range_m3_s is None
        else (pump.operating_range_m3_s[0] * k_q, pump.operating_range_m3_s[1] * k_q),
        name="A-orc as-installed truth curve (synthetic)",
        source="Phase C truth generator; oracle research arm only",
    )
    w0 = well_on_day(params, 0, cfg)
    nom = nominal_well_parameters()
    well = WellSystem(
        reservoir_pressure_pa=w0.reservoir_pa,
        productivity_index_m3_s_per_pa=w0.pi_m3s_per_pa,
        wellhead_pressure_pa=nom["wellhead_pa"],
        lift_height_m=nom["lift_m"],
        density_kg_m3=w0.density,
        friction_pa_per_m3s2=w0.friction_pa_per_m3s2,
    )
    return replace(base, pump=inst, well=well, speed_rpm=N_REF_RPM)
