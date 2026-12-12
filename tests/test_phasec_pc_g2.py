"""v0.6 Phase C, PC-G2: interval methods, CW3 derivatives (I-A vs I-B), frozen values.

Development seeds only; no evaluation seed ID and no key.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from pumpguard.phasec import identifiability as ia
from pumpguard.phasec.freeze import T_MON_CANDIDATES, T_MON_FROZEN, T_TRUTH
from pumpguard.phasec.model import nominal
from pumpguard.phasec.stats import (
    bootstrap_indices,
    clopper_pearson,
    cluster_bootstrap,
    newcombe_paired,
    wilson,
)
from pumpguard.phasec.streams import development_streams
from pumpguard.phasec.truthgen import GenerationConfig, generate_well

ROOT = Path(__file__).resolve().parents[1]
VERIFIER = ROOT / "scripts" / "phasec" / "verify_identifiability.py"

# Newcombe (1998), Table III, method 10, 95 % limits: (e, f, g, h, lower, upper).
NEWCOMBE_TABLE_III = [
    (36, 12, 2, 0, 0.0569, 0.3404),
    (20, 12, 2, 16, 0.0562, 0.3292),
    (18, 12, 2, 18, 0.0562, 0.3290),
    (36, 14, 0, 0, 0.1528, 0.4167),
    (35, 14, 0, 1, 0.1461, 0.4175),
    (18, 14, 0, 18, 0.1441, 0.3963),
    (2, 97, 1, 0, 0.8721, 0.9854),
    (1, 97, 1, 1, 0.8736, 0.9850),
    (0, 29, 1, 0, 0.6666, 0.9882),
    (2, 98, 0, 0, 0.9178, 0.9945),
    (1, 98, 0, 1, 0.9171, 0.9916),
    (0, 30, 0, 0, 0.8395, 1.0),
    (54, 0, 0, 0, -0.0664, 0.0664),
    (53, 0, 0, 1, -0.0729, 0.0729),
    (30, 0, 0, 24, -0.0358, 0.0358),
    (29, 0, 0, 25, -0.0354, 0.0354),
    (28, 0, 0, 26, -0.0352, 0.0352),
    (27, 0, 0, 27, -0.0351, 0.0351),
]


@pytest.mark.parametrize("row", NEWCOMBE_TABLE_III)
def test_newcombe_method_10_matches_table_iii(row: tuple[float, ...]) -> None:
    e, f, g, h, lo, hi = row
    got = newcombe_paired(int(e), int(f), int(g), int(h), 0.95)
    # the paper prints 4 decimals (one entry, 0.8736, is truncated rather than rounded)
    assert abs(got[0] - lo) <= 1.0e-4 + 1e-12
    assert abs(got[1] - hi) <= 1.0e-4 + 1e-12


def test_newcombe_keeps_negative_phi() -> None:
    """Erratum E-2: truncating a negative phi at 0 would not reproduce Table III."""
    assert newcombe_paired(36, 12, 2, 0)[0] == pytest.approx(0.0569, abs=1e-4)


def test_clopper_pearson_matches_registered_h13_table() -> None:
    for x, upper in ((0, 0.026144), (1, 0.036559), (2, 0.045534), (3, 0.053803)):
        assert clopper_pearson(x, 200, 0.995, sided="one")[1] == pytest.approx(upper, abs=5e-7)
    assert clopper_pearson(0, 10, 0.95)[0] == 0.0
    assert clopper_pearson(10, 10, 0.95)[1] == 1.0


def test_wilson_contains_point() -> None:
    lo, hi = wilson(3, 20, 1.96)
    assert lo < 0.15 < hi


def test_cluster_bootstrap_counts_undefined() -> None:
    units = [0, 1, 2, 3]
    idx = bootstrap_indices(4, 200, np.random.default_rng(0))

    def stat(u: list[int]) -> float | None:
        return None if 0 in u else float(np.mean(u))

    out = cluster_bootstrap(units, stat, idx)
    assert out["undefined"] > 2
    assert out["estimable"] is False
    assert out["95"] is None


def test_frozen_monitoring_duration() -> None:
    assert T_MON_FROZEN in T_MON_CANDIDATES
    assert T_TRUTH >= T_MON_FROZEN + 365
    GenerationConfig(t_mon=T_MON_FROZEN, t_truth=T_TRUTH)  # valid configuration


def test_t_mon_rule_on_r0_development_wells() -> None:
    """Registration 3.5 rule reproduced on R0 development wells 0-99."""
    days = []
    for s in range(100):
        r = generate_well(development_streams(s), "R0", measure_until=0)
        assert r.status == "valid"
        days.append(r.event.day if r.event is not None else 10**9)
    chosen = next(t for t in T_MON_CANDIDATES if 2 * sum(d < t for d in days) >= len(days))
    assert chosen == T_MON_FROZEN


def test_identifiability_polynomial_is_the_nominal_curve() -> None:
    m = ia._map()
    nom = nominal()
    for q in np.linspace(0.0, nom.q_max_3600, 9):
        assert m.poly(float(q)) == pytest.approx(float(nom.head_poly(q)), rel=1e-12, abs=1e-12)


def test_ia_matches_finite_differences() -> None:
    pts = ia.analysis_points()
    assert len(pts) == 23
    for pt in (pts[1], pts[7]):
        c = ia.OperatingCondition(pt["theta"])
        for sp in (0.95, 1.0):
            jr = ia.jacobian_rows(c, sp)
            num = np.zeros((4, len(ia.PARAMS)))
            for i, n in enumerate(ia.PARAMS):
                h = 1e-3 * ia.SCALES[n]

                def y(
                    d: float, n: str = n, c: ia.OperatingCondition = c, sp: float = sp
                ) -> np.ndarray:
                    return ia.jacobian_rows(c.at(**{n: c.theta[n] + d}), sp)["y"]

                num[:, i] = (8 * (y(h) - y(-h)) - (y(2 * h) - y(-2 * h))) / (12 * h)
            scale = np.abs(jr["jac"]).max(axis=1, keepdims=True)
            assert np.max(np.abs(num - jr["jac"]) / scale) < 1e-8


def test_p31_head_and_wear_collinear_under_s0() -> None:
    for pt in ia.analysis_points()[:5]:
        sj = ia.set_jacobian(ia.OperatingCondition(pt["theta"]), "S0")
        assert ia.block_rank(sj["stacked"], sj["names"], ("a_h", "w")) == 1


def test_ib_verifier_agrees_and_imports_no_pumpguard(tmp_path: Path) -> None:
    pytest.importorskip("mpmath")
    pt = ia.analysis_points()[4]
    c = ia.OperatingCondition(pt["theta"])
    conds = {}
    for k, (sp, w0) in {"nref": (1.0, False), "comm": (1.0, True)}.items():
        jr = ia.jacobian_rows(c, sp, epoch_w0=w0)
        conds[k] = {"jac": jr["jac"].tolist(), "y": jr["y"].tolist()}
    inp = tmp_path / "ia.json"
    inp.write_text(
        json.dumps(
            {
                "scales": ia.SCALES,
                "points": [{"label": pt["label"], "theta": pt["theta"], "conditions": conds}],
            }
        )
    )
    out = tmp_path / "v.json"
    proc = subprocess.run(
        [sys.executable, "-I", str(VERIFIER), str(inp), "--out", str(out)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    v = json.loads(out.read_text())
    assert v["result"] == "PASS"
    assert v["agreement"]["entries"] == 2 * 4 * 12
    s3 = v["structural"]["S3"]
    assert s3["blocks"]["('a_h', 'w')"]["structural_rank"] == 2
    assert v["structural"]["S0"]["blocks"]["('a_h', 'w')"]["structural_rank"] == 1
