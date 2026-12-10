"""Frozen configuration of protocol amendment 2 (v0.5) and the candidate band sets.

The band sets are computed from the frequency rule of amendment section 8.1 only
(:func:`candidate_bands` has no data argument, leakage check L12). The loader
(:func:`load_frozen_protocol`) refuses a configuration whose SHA-256 does not
match the freeze record and ``CHANGELOG.md`` (leakage check L8), or whose band
lists differ from the rule.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

__all__ = [
    "D0",
    "Band",
    "BandSets",
    "FrozenConfigError",
    "FrozenProtocol",
    "G2Amendment",
    "candidate_bands",
    "default_config_path",
    "default_g2_amendment_path",
    "load_frozen_protocol",
    "load_g2_amendment",
    "sha256_file",
]

Band = tuple[int, int]

#: v0.4 default demodulation band, 0.1-0.4 fs at 64 kHz (amendment section 8.1).
D0: Band = (6400, 25600)

# Frozen rule of amendment section 8.1. Changing any of these is an amendment.
_BANDWIDTHS_HZ: tuple[int, ...] = (2000, 4000, 8000, 16000)
_F_LO_MIN_HZ = 1000
_F_HI_MAX_HZ = 27000
_SWITCHING_HZ = 16000


class FrozenConfigError(ValueError):
    """The configuration is not the frozen, hash-verified v0.5 configuration."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = list(problems)
        super().__init__("frozen configuration check failed:\n  - " + "\n  - ".join(problems))


@dataclass(frozen=True)
class BandSets:
    """Candidate band sets of amendment section 8.1, in the config's order."""

    grid: tuple[Band, ...]
    excluded: tuple[Band, ...]
    eligible: tuple[Band, ...]
    full: tuple[Band, ...]
    d0: Band

    def as_lists(self) -> dict[str, list[list[int]]]:
        return {
            "grid_44": [list(b) for b in self.grid],
            "excluded_9": [list(b) for b in self.excluded],
            "eligible_35": [list(b) for b in self.eligible],
            "full_45": [list(b) for b in self.full],
        }


def candidate_bands(
    *,
    bandwidths_hz: tuple[int, ...] = _BANDWIDTHS_HZ,
    f_lo_min_hz: int = _F_LO_MIN_HZ,
    f_hi_max_hz: int = _F_HI_MAX_HZ,
    switching_frequency_hz: int = _SWITCHING_HZ,
    default_d0: Band = D0,
) -> BandSets:
    """Band sets from the frequency rule alone (no data argument, check L12).

    Lower edges ``f_lo = f_lo_min + m * B / 2`` with ``f_lo + B <= f_hi_max``, for each
    bandwidth ``B`` in order. A band is excluded if ``f_lo <= switching <= f_hi`` (edges
    count as inside). ``full`` is the grid followed by D0.
    """
    grid: list[Band] = []
    for bw in bandwidths_hz:
        if bw % 2:
            raise ValueError("bandwidths must be even so that B/2 is a whole number of Hz")
        f_lo = f_lo_min_hz
        while f_lo + bw <= f_hi_max_hz:
            grid.append((f_lo, f_lo + bw))
            f_lo += bw // 2
    excluded = [b for b in grid if b[0] <= switching_frequency_hz <= b[1]]
    eligible = [b for b in grid if b not in excluded]
    return BandSets(
        grid=tuple(grid),
        excluded=tuple(excluded),
        eligible=tuple(eligible),
        full=(*grid, default_d0),
        d0=default_d0,
    )


def sha256_file(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def default_config_path() -> Path:
    """``docs/protocol/amendment-v0.5-config.json`` of a source checkout.

    The docs are not installed with the package; this only works from a clone.
    """
    return Path(__file__).resolve().parents[3] / "docs/protocol/amendment-v0.5-config.json"


@dataclass(frozen=True)
class FrozenProtocol:
    """Registered values read from the hash-verified frozen configuration."""

    config: dict[str, Any] = field(repr=False)
    config_path: str
    config_sha256: str
    amendment_sha256: str
    bands: BandSets
    verified: bool

    # Convenience accessors for registered values (all read from ``config``).
    @property
    def primary_condition(self) -> str:
        return str(self.config["primary_condition"])

    @property
    def fs_hz(self) -> float:
        return float(self.config["fs_hz"])

    @property
    def bearing_geometry(self) -> str:
        return str(self.config["bearing_geometry"])

    @property
    def delta(self) -> float:
        return float(self.config["selection"]["delta"])

    @property
    def inner_k(self) -> int:
        return int(self.config["selection"]["inner_k"])

    @property
    def inner_seed_base(self) -> int:
        return int(self.config["selection"]["inner_seed_base"])

    @property
    def outer_k(self) -> int:
        return int(self.config["outer"]["k"])

    @property
    def outer_seed(self) -> int:
        return int(self.config["outer"]["seed"])

    def statistic(self, name: str) -> dict[str, Any]:
        value: dict[str, Any] = self.config["statistics"][name]
        return value

    @property
    def p2_alpha(self) -> float:
        return float(self.config["decision"]["P2_alpha"])

    def gate(self, name: str) -> dict[str, Any]:
        value: dict[str, Any] = self.config["gates"][name]
        return value

    @property
    def synthetic(self) -> dict[str, Any]:
        value: dict[str, Any] = self.config["synthetic"]
        return value


def _as_bands(value: Any) -> tuple[Band, ...]:
    return tuple((int(b[0]), int(b[1])) for b in value)


def load_frozen_protocol(
    config_path: str | Path | None = None,
    *,
    freeze_record: str | Path | None = None,
    changelog: str | Path | None = None,
    repo_root: str | Path | None = None,
) -> FrozenProtocol:
    """Load the v0.5 config and verify it against the freeze record (check L8).

    Checks, all of which must pass:

    * ``protocol_status`` is ``FROZEN`` in the config and in the freeze record;
    * SHA-256 of the config file and of the amendment Markdown equal the values in
      the freeze record, and both values appear in ``CHANGELOG.md``;
    * the band lists in the config equal :func:`candidate_bands` from the frozen rule,
      and the config's rule parameters equal the frozen rule.

    Defaults: the freeze record next to the config, and ``CHANGELOG.md`` and the
    amendment two levels above it (the repository layout).

    Raises :class:`FrozenConfigError` listing every failed check.
    """
    cfg_path = Path(config_path) if config_path is not None else default_config_path()
    root = Path(repo_root) if repo_root is not None else cfg_path.resolve().parents[2]
    record_path = (
        Path(freeze_record)
        if freeze_record is not None
        else cfg_path.parent / "amendment-v0.5-freeze-record.json"
    )
    changelog_path = Path(changelog) if changelog is not None else root / "CHANGELOG.md"

    problems: list[str] = []
    raw = cfg_path.read_bytes()
    config: dict[str, Any] = json.loads(raw.decode("utf-8"))
    config_sha = hashlib.sha256(raw).hexdigest()

    if config.get("protocol_status") != "FROZEN":
        problems.append(f"config protocol_status is {config.get('protocol_status')!r}, not FROZEN")

    record: dict[str, Any] = {}
    if record_path.is_file():
        record = json.loads(record_path.read_text(encoding="utf-8"))
    else:
        problems.append(f"freeze record not found: {record_path}")
    if record and record.get("protocol_status") != "FROZEN":
        problems.append("freeze record protocol_status is not FROZEN")

    amendment_sha = ""
    if record:
        expected_cfg = record.get("config", {}).get("sha256")
        if config_sha != expected_cfg:
            problems.append(
                f"config SHA-256 {config_sha} does not match the freeze record {expected_cfg}"
            )
        amendment_rel = record.get("amendment", {}).get("path", "")
        amendment_path = root / amendment_rel
        if amendment_rel and amendment_path.is_file():
            amendment_sha = sha256_file(amendment_path)
            expected_md = record.get("amendment", {}).get("sha256")
            if amendment_sha != expected_md:
                problems.append(
                    f"amendment SHA-256 {amendment_sha} does not match the freeze record "
                    f"{expected_md}"
                )
        else:
            problems.append(f"amendment file not found: {amendment_path}")

    if changelog_path.is_file():
        text = changelog_path.read_text(encoding="utf-8")
        for label, digest in (("config", config_sha), ("amendment", amendment_sha)):
            if digest and digest not in text:
                problems.append(f"{label} SHA-256 {digest} is not recorded in {changelog_path}")
    else:
        problems.append(f"CHANGELOG not found: {changelog_path}")

    bands = candidate_bands()
    rule = config.get("bands", {}).get("rule", {})
    frozen_rule = {
        "bandwidths_hz": list(_BANDWIDTHS_HZ),
        "f_lo_min_hz": _F_LO_MIN_HZ,
        "f_hi_max_hz": _F_HI_MAX_HZ,
        "switching_frequency_hz": _SWITCHING_HZ,
    }
    for key, value in frozen_rule.items():
        if rule.get(key) != value:
            problems.append(f"bands.rule.{key} is {rule.get(key)!r}, frozen rule says {value!r}")
    cfg_bands = config.get("bands", {})
    if _as_bands([cfg_bands.get("default_D0", [])]) != (D0,):
        problems.append(f"bands.default_D0 is {cfg_bands.get('default_D0')!r}, expected {D0}")
    for key, expected in bands.as_lists().items():
        if _as_bands(cfg_bands.get(key, [])) != _as_bands(expected):
            problems.append(f"bands.{key} differs from the set computed from the frozen rule")

    if problems:
        raise FrozenConfigError(problems)
    return FrozenProtocol(
        config=config,
        config_path=str(cfg_path),
        config_sha256=config_sha,
        amendment_sha256=amendment_sha,
        bands=bands,
        verified=True,
    )


@dataclass(frozen=True)
class G2Amendment:
    """Gate G2 criteria of amendment 2.1 (v0.5.1), read from its config.

    ``draft`` is true when the config is not frozen; results computed with a draft
    amendment are labelled "DRAFT, not a gate result".
    """

    config: dict[str, Any] = field(repr=False)
    config_path: str
    config_sha256: str
    amendment_sha256: str
    draft: bool

    @property
    def number(self) -> str:
        return str(self.config["amendment_number"])

    @property
    def g2(self) -> dict[str, Any]:
        value: dict[str, Any] = self.config["gates"]["G2"]
        return value


def default_g2_amendment_path() -> Path:
    """``docs/protocol/amendment-v0.5.1-config.json`` of a source checkout."""
    return Path(__file__).resolve().parents[3] / "docs/protocol/amendment-v0.5.1-config.json"


def load_g2_amendment(
    config_path: str | Path | None = None,
    *,
    base: FrozenProtocol,
    allow_draft: bool = False,
    freeze_record: str | Path | None = None,
    changelog: str | Path | None = None,
    repo_root: str | Path | None = None,
) -> G2Amendment:
    """Load the amendment 2.1 config for gate G2 and check it.

    Always: its ``base_config_sha256`` and ``base_amendment_sha256`` equal the hashes of
    the frozen amendment 2 that ``base`` was loaded from.

    If ``protocol_status`` is ``FROZEN``: the SHA-256 of the config and of the amendment
    Markdown equal the freeze record (default ``amendment-v0.5.1-freeze-record.json`` next
    to the config), and both appear in ``CHANGELOG.md``.

    If it is not frozen, loading is refused unless ``allow_draft`` is true.

    Raises :class:`FrozenConfigError` listing every failed check.
    """
    cfg_path = Path(config_path) if config_path is not None else default_g2_amendment_path()
    root = Path(repo_root) if repo_root is not None else cfg_path.resolve().parents[2]
    raw = cfg_path.read_bytes()
    config: dict[str, Any] = json.loads(raw.decode("utf-8"))
    config_sha = hashlib.sha256(raw).hexdigest()
    problems: list[str] = []

    if config.get("base_config_sha256") != base.config_sha256:
        problems.append(
            f"base_config_sha256 {config.get('base_config_sha256')} is not the loaded "
            f"amendment 2 config {base.config_sha256}"
        )
    if config.get("base_amendment_sha256") != base.amendment_sha256:
        problems.append(
            f"base_amendment_sha256 {config.get('base_amendment_sha256')} is not the loaded "
            f"amendment 2 text {base.amendment_sha256}"
        )
    if "G2" not in config.get("gates", {}):
        problems.append("config has no gates.G2")

    status = config.get("protocol_status")
    draft = status != "FROZEN"
    amendment_sha = ""
    md_path = root / str(config.get("amendment", ""))
    if md_path.is_file():
        amendment_sha = sha256_file(md_path)
    else:
        problems.append(f"amendment file not found: {md_path}")

    if draft:
        if not allow_draft:
            problems.append(
                f"amendment 2.1 config protocol_status is {status!r}, not FROZEN; it has not "
                "been signed off (pass allow_draft only for a labelled DRAFT check)"
            )
    else:
        record_path = (
            Path(freeze_record)
            if freeze_record is not None
            else cfg_path.parent / "amendment-v0.5.1-freeze-record.json"
        )
        changelog_path = Path(changelog) if changelog is not None else root / "CHANGELOG.md"
        record: dict[str, Any] = {}
        if record_path.is_file():
            record = json.loads(record_path.read_text(encoding="utf-8"))
        else:
            problems.append(f"freeze record not found: {record_path}")
        if record:
            if record.get("protocol_status") != "FROZEN":
                problems.append("freeze record protocol_status is not FROZEN")
            if config_sha != record.get("config", {}).get("sha256"):
                problems.append(f"config SHA-256 {config_sha} does not match the freeze record")
            if amendment_sha != record.get("amendment", {}).get("sha256"):
                problems.append(
                    f"amendment SHA-256 {amendment_sha} does not match the freeze record"
                )
        if changelog_path.is_file():
            text = changelog_path.read_text(encoding="utf-8")
            for label, digest in (("config", config_sha), ("amendment", amendment_sha)):
                if digest and digest not in text:
                    problems.append(f"{label} SHA-256 {digest} is not recorded in CHANGELOG")
        else:
            problems.append(f"CHANGELOG not found: {changelog_path}")

    if problems:
        raise FrozenConfigError(problems)
    return G2Amendment(
        config=config,
        config_path=str(cfg_path),
        config_sha256=config_sha,
        amendment_sha256=amendment_sha,
        draft=draft,
    )
