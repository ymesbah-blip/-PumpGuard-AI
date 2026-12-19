"""v0.7 Phase D: model form and uncertainty propagation (synthetic E1/E2 only).

Opt-in options and analysis code registered in PD-G0a v3.1 (owner-accepted 2026-12-18).
Nothing here changes an engine, advisor or scenario default: with no option the Phase C
harness output is byte-identical to the frozen baseline (tested).

* :mod:`.d2`: D2 commissioning-offset correction with a propagated (working-approximation)
  wear SD.
* :mod:`.d1`: D1 bearing growth-form mixture for the advisor's bearing failure day.
* :mod:`.streams`: development planning wells (seed IDs 2000-2999).
"""
