"""Values fixed by the PC-G2 development freeze (D-45, Proposed until the owner merges it).

They come from registered rules applied to development seeds only
(``docs/research/v06-phase-c-pc-g2-freeze.md``). The PC-G1 defaults in
:class:`~pumpguard.phasec.truthgen.GenerationConfig` are left unchanged so that the PC-G1
evidence stays reproducible; the evaluation pipeline must pass these values explicitly.
"""

from __future__ import annotations

__all__ = ["T_MON_CANDIDATES", "T_MON_FROZEN", "T_TRUTH"]

#: Registration 3.5: candidates for the monitoring duration (days).
T_MON_CANDIDATES = (365, 548, 730, 1095)
#: Registration 3.5 rule on R0 development wells 0-99: 50 of 100 have an event before
#: day 548 (38 before 365). Fragile: exactly at the 50 % threshold.
T_MON_FROZEN = 548
#: Registration 3.5 (unchanged): T_truth = 2000 >= T_mon + 365.
T_TRUTH = 2000
