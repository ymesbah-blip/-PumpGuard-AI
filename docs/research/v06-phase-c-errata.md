# v0.6 Phase C: errata to descriptive statements

The registration (`v06-phase-c-registration.md`) is frozen at the PC-G0 merge (`3d0e2b8`) and
is not edited. Corrections to descriptive statements that change no procedure, threshold or
hypothesis are recorded here.

| # | Where | Registered text | Correction | Found | Effect |
|---|---|---|---|---|---|
| E-1 | Registration §7.4 | "PHDE clips the trend slope to the prior growth range" | PHDE clips its bearing-growth trend slope to the **fixed bounds 1e-4 to 0.2 per day** (`src/pumpguard/twin/phde.py`, `_bearing_trend`: `lo_g, hi_g = 1e-4, 0.2`), not to the prior's growth range. | PC-G1 (D-44) | None on procedure. The archive's clipping indicator is computed against these bounds and is labelled *derived* (`growth_clipped_derived`), because the frozen code exposes no clip flag. No engine change. |
| E-2 | Registration §8.2 (paired binary differences) | "φ is truncated at 0 when negative, as Newcombe specifies"; "tested against the worked examples in Newcombe (1998), Table II" | Newcombe (1998) method 10 does **not** truncate a negative φ: it replaces the numerator of φ by max(eh − fg − n/2, 0) only when eh > fg, and keeps a negative φ as it is. The worked limits are in **Table III**. Truncation would fail 4 of its 18 rows; `pumpguard.phasec.stats.newcombe_paired` follows the paper and reproduces all 18 rows to the printed 4 decimals (`tests/test_phasec_pc_g2.py`). | PC-G2 (D-45, Proposed) | None on procedure: the registered method is Newcombe's method 10, implemented as published. Affects only PC-G4 paired contrasts; none has been computed on evaluation data. |
