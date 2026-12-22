"""Ranks, Fisher information and profile likelihoods of the CW3 module (registration 4).

Known answers on small matrices, plus agreement with the committed PC-G2 record at three of its
analysis points. Nothing is estimated here and no well is generated.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from pumpguard.phasec import identifiability as ia

DETAIL = (
    Path(__file__).resolve().parents[1]
    / "docs" / "results" / "phase-c" / "pc-g2" / "identifiability_detail.json"
)  # fmt: skip
#: M0 at w = 0 and w = 0.05, and one mismatched (M3) point.
LABELS = ("M0 w=0.0", "M0 w=0.05", "M3 #4")


@pytest.fixture(scope="module")
def record() -> dict[str, Any]:
    return json.loads(DETAIL.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def points(record: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {p["label"]: p for p in record["points"]}


def _single_block(jt: np.ndarray, names: tuple[str, ...], count: int = 1) -> dict[str, Any]:
    return {"names": names, "blocks": [{"count": count, "jt": jt}]}


def _infeasible() -> ia.OperatingCondition:
    """A pump whose head is far below what the well needs: no operating point exists."""
    return ia.OperatingCondition({**dict.fromkeys(ia.PARAMS, 0.0), "a_h": -0.9})


# ------------------------------------------------------------------ known answers


def test_local_rank_finds_the_null_direction() -> None:
    r = ia.local_rank(np.array([[1.0, 1.0], [2.0, 2.0]]))
    assert r["rank"] == 1
    v = np.array(r["null_basis"])[:, 0]
    assert abs(v[0]) == pytest.approx(1 / math.sqrt(2))
    assert v[0] == pytest.approx(-v[1])


def test_local_rank_flags_weak_directions_without_losing_rank() -> None:
    r = ia.local_rank(np.diag([1.0, 1e-4]))
    assert r["rank"] == 2
    assert r["weak"] == [1]
    assert np.array(r["null_basis"]).size == 0


def test_fisher_gives_the_cramer_rao_bound() -> None:
    # independent parameters: SD = 1 / (sensitivity * sqrt(readings))
    f = ia.fisher(_single_block(np.diag([2.0, 0.1]), ("x", "y"), count=25))
    assert f["full_rank"]
    assert f["crlb_sd"]["x"] == pytest.approx(0.1)
    assert f["crlb_sd"]["y"] == pytest.approx(2.0)
    assert f["cond"] == pytest.approx(400.0)
    assert f["practically_identifiable"] == ["x"]  # y exceeds the 0.5 scale limit


def test_fisher_names_only_the_confounded_parameters() -> None:
    jt = np.array([[1.0, 1.0, 0.0], [0.0, 0.0, 3.0]])
    f = ia.fisher(_single_block(jt, ("x", "y", "z")))
    assert (f["rank"], f["full_rank"], f["crlb_sd"]) == (2, False, None)
    assert f["not_identifiable"] == ["x", "y"]
    # holding x at its true value removes the confounding
    assert ia.fisher(_single_block(jt, ("x", "y", "z")), only=("y", "z"))["full_rank"]


def test_no_operating_point_is_reported_not_raised() -> None:
    cond = _infeasible()
    assert ia.jacobian_rows(cond, 1.0) == {"feasible": False}
    assert ia.set_jacobian(cond, "S1") == {"feasible": False, "condition": "lo"}
    assert ia.profile_likelihood(cond, "S0", "w", ("a_h",)) == {"feasible": False}


# ------------------------------------------------------------------ the committed record


@pytest.mark.parametrize("label", LABELS)
@pytest.mark.parametrize("name", sorted(ia.SETS))
def test_ranks_match_the_pc_g2_record(points: dict[str, Any], label: str, name: str) -> None:
    pt = points[label]
    want = pt["sets"][name]
    sj = ia.set_jacobian(ia.OperatingCondition(pt["theta"]), name)
    assert sj["feasible"]
    assert sj["singular"] == want["singular"]
    assert list(sj["names"]) == want["parameters"]
    assert ia.local_rank(sj["stacked"])["rank"] == want["local"]["rank"]
    for block, rank in want["blocks"].items():
        cols = tuple(block.strip("()").replace("'", "").split(", "))
        assert ia.block_rank(sj["stacked"], sj["names"], cols) == rank, block


@pytest.mark.parametrize("label", LABELS)
@pytest.mark.parametrize("other", ["a_h", "g_rho"])
def test_pairwise_fisher_matches_the_pc_g2_record(
    points: dict[str, Any], label: str, other: str
) -> None:
    pt = points[label]
    want = pt["sets"]["S3"]["pairwise_w"][other]
    sj = ia.set_jacobian(ia.OperatingCondition(pt["theta"]), "S3")
    got = ia.fisher(sj, only=("w", other))
    assert got["full_rank"] == want["full_rank"]
    assert got["cond"] == pytest.approx(want["cond"], rel=1e-6)
    assert got["crlb_sd"] == pytest.approx(want["crlb_sd"], rel=1e-6)


@pytest.mark.parametrize("other", ["a_h", "g_rho"])
def test_wear_profile_matches_the_pc_g2_record(record: dict[str, Any], other: str) -> None:
    label = "M0 w=0.05"
    theta = next(p["theta"] for p in record["points"] if p["label"] == label)
    want = next(
        p
        for p in record["profiles"]
        if (p["well"], p["set"], p["param"], p["profiled"]) == (label, "S3", "w", [other])
    )
    got = ia.profile_likelihood(ia.OperatingCondition(theta), "S3", "w", (other,))
    assert got["grid"] == want["grid"]
    assert got["delta_loglik"][4] == pytest.approx(0.0, abs=1e-9)  # the truth fits exactly
    assert got["delta_loglik"] == pytest.approx(want["delta_loglik"], rel=1e-5, abs=1e-6)
    assert got["flat"] == want["flat"]


def test_constant_speed_wear_profile_is_flat_when_head_deficit_is_free() -> None:
    """P3.1 seen through the likelihood: at one speed a head deficit absorbs any wear."""
    cond = ia.OperatingCondition({**dict.fromkeys(ia.PARAMS, 0.0), "w": 0.05})
    grid = np.array([-1.0, 0.0, 1.0])
    confounded = ia.profile_likelihood(cond, "S0", "w", ("a_h",), grid)
    assert confounded["flat"]
    assert confounded["max_delta"] < 1e-6
    # a free intake-gauge bias cannot absorb it
    assert not ia.profile_likelihood(cond, "S0", "w", ("b_in",), grid)["flat"]
