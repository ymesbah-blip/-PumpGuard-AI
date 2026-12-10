"""Direct tests for the shared input-validation helpers in ``pumpguard._validation``.

These helpers guard every public signal-processing entry point (and ``require_band`` is used
by the frozen band-selection code), so their accept/reject boundaries are pinned here.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from pumpguard._validation import as_signal, require_band, require_positive

# ------------------------------------------------------------------ as_signal


@pytest.mark.parametrize(
    "value",
    [
        [1.0, 2.0, 3.0],
        (1, 2, 3),
        np.arange(5, dtype=np.int32),
        np.array([0.5], dtype=np.float32),
        [True, False],
    ],
)
def test_as_signal_returns_float64_1d(value):
    x = as_signal(value)
    assert isinstance(x, np.ndarray)
    assert x.dtype == np.float64
    assert x.ndim == 1
    np.testing.assert_array_equal(x, np.asarray(value, dtype=np.float64))


def test_as_signal_keeps_values_exactly():
    data = np.array([-1e300, -1.5, 0.0, 1e-300, 2.25, 1e300])
    np.testing.assert_array_equal(as_signal(data), data)


@pytest.mark.parametrize(
    "value",
    [[], np.empty(0), np.zeros((2, 3)), np.zeros((4, 1)), 3.0, np.float64(3.0)],
    ids=["empty-list", "empty-array", "2d", "column", "python-scalar", "numpy-scalar"],
)
def test_as_signal_rejects_wrong_shape(value):
    with pytest.raises(ValueError, match="non-empty 1-D array"):
        as_signal(value)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_as_signal_rejects_non_finite(bad):
    with pytest.raises(ValueError, match="NaN or infinite"):
        as_signal([0.0, bad, 1.0])


def test_as_signal_names_the_argument_in_errors():
    with pytest.raises(ValueError, match="^vibration must"):
        as_signal([], name="vibration")
    with pytest.raises(ValueError, match="^current contains"):
        as_signal([math.nan], name="current")


def test_as_signal_rejects_non_numeric():
    with pytest.raises(ValueError, match="could not convert"):
        as_signal(["a", "b"])


# ------------------------------------------------------------- require_positive


@pytest.mark.parametrize("value", [1, 1.5, 1e-300, 1e300, np.float32(2.0), np.int64(7), "3.5"])
def test_require_positive_accepts_and_returns_float(value):
    v = require_positive("fs", value)
    assert isinstance(v, float)
    assert v == float(value)


@pytest.mark.parametrize("value", [0, 0.0, -0.0, -1, -1e-300, math.nan, math.inf, -math.inf])
def test_require_positive_rejects(value):
    with pytest.raises(ValueError, match="fs must be a positive finite number"):
        require_positive("fs", value)


def test_require_positive_reports_the_given_value():
    with pytest.raises(ValueError, match=r"got -2\.5"):
        require_positive("rpm", -2.5)


def test_require_positive_rejects_non_numbers():
    with pytest.raises((ValueError, TypeError)):
        require_positive("fs", "fast")
    with pytest.raises(TypeError):
        require_positive("fs", None)  # type: ignore[arg-type]


# ----------------------------------------------------------------- require_band


def test_require_band_accepts_and_returns_floats():
    low, high = require_band((100, 2000), fs=10_000)
    assert (low, high) == (100.0, 2000.0)
    assert isinstance(low, float)
    assert isinstance(high, float)


def test_require_band_accepts_any_sequence_of_two():
    assert require_band([1.0, 2.0], fs=10.0) == (1.0, 2.0)  # type: ignore[arg-type]
    assert require_band(np.array([1.0, 2.0]), fs=10.0) == (1.0, 2.0)  # type: ignore[arg-type]


def test_require_band_open_interval_just_inside_limits():
    fs = 1000.0
    eps = 1e-9
    assert require_band((eps, fs / 2 - eps), fs) == (eps, fs / 2 - eps)


@pytest.mark.parametrize(
    "band",
    [
        (0.0, 100.0),  # low on the lower limit
        (-10.0, 100.0),  # negative low
        (100.0, 100.0),  # empty band
        (200.0, 100.0),  # reversed
        (100.0, 500.0),  # high on the Nyquist limit (fs = 1000)
        (100.0, 600.0),  # above Nyquist
        (math.nan, 100.0),
        (100.0, math.nan),
        (100.0, math.inf),
    ],
)
def test_require_band_rejects(band):
    with pytest.raises(ValueError, match=r"band must satisfy 0 < low < high < fs/2 \(500 Hz\)"):
        require_band(band, fs=1000.0)


def test_require_band_rejects_short_input():
    with pytest.raises(IndexError):
        require_band((1.0,), fs=10.0)  # type: ignore[arg-type]
