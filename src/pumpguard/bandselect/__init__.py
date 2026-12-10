"""Training-only demodulation band selection (protocol amendment 2, v0.5).

Implements the frozen protocol ``docs/protocol/amendment-v0.5-demodulation-band-selection.md``
and reads every registered value from its hash-verified config. Nothing here changes
the v0.4 code paths.

Typical use (synthetic data shown; the real run needs the project owner's approval)::

    from pumpguard.bandselect import load_frozen_protocol, synthetic_cube, run_band_selection
    protocol = load_frozen_protocol()          # verifies the SHA-256 freeze record (L8)
    cube = synthetic_cube(protocol, resonance_hz=3000)
    results = run_band_selection(cube, protocol, permutations=200)

Pieces named in amendment section 14: :func:`candidate_bands`, :func:`band_feature_cube`,
:func:`select_band_nested`, :func:`run_band_selection`, :func:`paired_bootstrap_delta`,
:func:`permutation_test` and :func:`write_results`.
"""

from __future__ import annotations

from ._config import (
    D0,
    Band,
    BandSets,
    FrozenConfigError,
    FrozenProtocol,
    G2Amendment,
    candidate_bands,
    default_config_path,
    default_g2_amendment_path,
    load_frozen_protocol,
    load_g2_amendment,
)
from ._features import BandCube, band_feature_cube, segment_band_features
from ._paderborn import build_paderborn_cube, check_gate_g2, provenance_report
from ._report import write_results
from ._run import RunLog, check_gate_g3, run_band_selection
from ._selection import (
    ARMS,
    ArmResult,
    FoldFit,
    apply_delta_rule,
    binary_balanced_accuracy,
    fit_threshold,
    outer_fold_of_bearing,
    pick_band,
    run_arm,
    select_band_kurtosis,
    select_band_nested,
)
from ._stats import (
    clopper_pearson,
    decide,
    marginal_interval,
    paired_bootstrap_delta,
    permutation_p_value,
    permutation_test,
    reproducible_band,
)
from ._synthetic import evaluate_g4, evaluate_g5, synthetic_cube

__all__ = [
    "ARMS",
    "D0",
    "ArmResult",
    "Band",
    "BandCube",
    "BandSets",
    "FoldFit",
    "FrozenConfigError",
    "FrozenProtocol",
    "G2Amendment",
    "RunLog",
    "apply_delta_rule",
    "band_feature_cube",
    "build_paderborn_cube",
    "binary_balanced_accuracy",
    "candidate_bands",
    "check_gate_g2",
    "check_gate_g3",
    "clopper_pearson",
    "decide",
    "default_config_path",
    "default_g2_amendment_path",
    "evaluate_g4",
    "evaluate_g5",
    "fit_threshold",
    "load_frozen_protocol",
    "load_g2_amendment",
    "marginal_interval",
    "outer_fold_of_bearing",
    "paired_bootstrap_delta",
    "permutation_p_value",
    "permutation_test",
    "provenance_report",
    "pick_band",
    "reproducible_band",
    "run_arm",
    "run_band_selection",
    "segment_band_features",
    "select_band_kurtosis",
    "select_band_nested",
    "synthetic_cube",
    "write_results",
]
