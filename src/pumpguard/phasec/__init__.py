"""v0.6 Phase C, PC-G1: synthetic truth generator and its controls.

Implements ``docs/research/v06-phase-c-registration.md`` (D-43) sections 2, 3, 5 and 11.
Everything here is **synthetic**. No number is derived from a manufacturer or from field data,
and nothing here is evidence of real ESP diagnostic accuracy.

Modules:

* :mod:`.streams`: development entropy, key-file handling, per-well random substreams;
* :mod:`.model`: the nominal model the engines assume and the as-installed truth curves;
* :mod:`.truthgen`: the truth generator (mismatch, degradation, events, measurements);
* :mod:`.harness`: runs the frozen engines on measurements only (it never sees truth);
* :mod:`.oracle`: builds the A-orc research arm's site from truth (the only bridge);
* :mod:`.controls`: truth-randomisation identity and the positive leakage control.

The condition engines, the advisor and the exporters in :mod:`pumpguard.twin` never import
this package (``tests/test_phasec_isolation.py``).
"""
