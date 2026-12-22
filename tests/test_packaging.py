"""Licence files, dependency pins and tool versions stay consistent with each other."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def _requirements() -> dict[str, str]:
    """Name -> version specifier of every direct dependency in pyproject.toml."""
    out = {}
    for block in re.findall(r"^(?:dependencies|dev|ml) = \[(.*?)\]$", _read("pyproject.toml"),
                            re.M | re.S):  # fmt: skip
        for name, spec in re.findall(r'"([A-Za-z0-9_-]+)([^"]*)"', block):
            out[name.lower()] = spec
    return out


def _pins() -> dict[str, set[str]]:
    """Name -> pinned versions (one per Python range) in constraints.txt."""
    out: dict[str, set[str]] = {}
    for name, version in re.findall(r"^([A-Za-z0-9_.-]+)==([^\s;]+)", _read("constraints.txt"),
                                    re.M):  # fmt: skip
        out.setdefault(name.lower(), set()).add(version)
    return out


def test_notice_is_shipped_with_the_licence() -> None:
    assert 'license-files = ["LICENSE", "NOTICE"]' in _read("pyproject.toml")


def test_vendored_code_has_its_licence_and_a_notice_entry() -> None:
    notice = _read("NOTICE")
    vendor = ROOT / "web" / "vendor"
    bundles = sorted(vendor.glob("*.js"))
    assert bundles
    for bundle in bundles:
        assert f"web/vendor/{bundle.name}" in notice
        licence = vendor / (bundle.name.split(".")[0] + ".LICENSE")
        assert "Permission is hereby granted" in licence.read_text(encoding="utf-8")
        assert f"web/vendor/{licence.name}" in notice


def test_every_direct_dependency_is_pinned_within_its_range() -> None:
    specifiers = pytest.importorskip("packaging.specifiers")
    requirements, pins = _requirements(), _pins()
    assert {"numpy", "pandas", "scipy", "matplotlib", "scikit-learn", "mypy"} <= set(requirements)
    for name, spec in requirements.items():
        assert name in pins, f"{name} is missing from constraints.txt"
        for version in pins[name]:
            assert specifiers.SpecifierSet(spec).contains(version), (name, spec, version)


def test_pre_commit_and_ci_use_the_same_ruff() -> None:
    m = re.search(r"ruff-pre-commit\s+rev: v(\S+)", _read(".pre-commit-config.yaml"))
    assert m is not None
    assert _pins()["ruff"] == {m.group(1)}
