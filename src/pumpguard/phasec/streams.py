"""Seeds, keys and random substreams (registration section 5).

Every well's randomness comes from

    numpy.random.SeedSequence(entropy=E, spawn_key=(well_seed_id, substream, attempt))

driving ``Generator(PCG64(...))``. ``E`` is the public development entropy for
development wells (seed IDs 0-999), or ``int.from_bytes(key, "big")`` for an evaluation key.

Key hygiene: an evaluation key is read only from the file named by
``PUMPGUARD_EVAL_KEY_FILE``, its SHA-256 is checked against the registered commitment
before anything is generated, and neither the key, its hex form nor the derived integer is
ever logged, printed, returned in a representation or written to an output. Only the result
of the hash check is reported. No evaluation run is authorised by this module: PC-G3 and
PC-G4 each need a separate owner execution approval.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

__all__ = [
    "DEV_ENTROPY",
    "DEV_SEED_RANGE",
    "KEY_ENV_VAR",
    "PC_G3_SEED_RANGE",
    "PC_G4_SEED_RANGE",
    "REGISTERED_KEY_SHA256",
    "SUBSTREAMS",
    "EvaluationKeyError",
    "WellStreams",
    "development_streams",
    "evaluation_streams",
    "load_evaluation_entropy",
]

#: Public development entropy (registration section 5).
DEV_ENTROPY = 0x5048415345430000
#: Inclusive seed-ID ranges.
DEV_SEED_RANGE = (0, 999)
PC_G3_SEED_RANGE = (30000, 34999)
PC_G4_SEED_RANGE = (35000, 39999)
#: Environment variable naming the key file (outside the repository).
KEY_ENV_VAR = "PUMPGUARD_EVAL_KEY_FILE"
#: SHA-256 of the raw 32 key bytes, as registered before the merge of D-43.
REGISTERED_KEY_SHA256 = {
    "KEY-G3": "f4e78c6da3ac7d5a7fd728023563d4ea68a7cae4296a83482bdbf7aac9ec445f",
    "KEY-G4": "88abe12699a938376e84cf3823e03ce08e98d3f17e87c565fb1912badb55976f",
}
_GATE_RANGES = {"KEY-G3": PC_G3_SEED_RANGE, "KEY-G4": PC_G4_SEED_RANGE}

#: Registered substreams. The attempt index is used by substream 1 only.
SUBSTREAMS = {
    "truth": 1,
    "degradation": 2,
    "sensor": 3,
    "vibration": 4,
    "speed_schedule": 5,
}


class EvaluationKeyError(RuntimeError):
    """The key file is missing, malformed or does not match the registered commitment."""


@dataclass(frozen=True)
class WellStreams:
    """Factory of one well's substream generators.

    ``repr`` never shows the entropy, so an evaluation key cannot reach a log by accident.
    """

    well_seed_id: int
    _entropy: int = field(repr=False)
    label: str = "development"

    def generator(self, substream: str, attempt: int = 0) -> np.random.Generator:
        code = SUBSTREAMS[substream]
        if attempt and code != 1:
            raise ValueError("only the truth-parameter substream takes an attempt index")
        if not 0 <= attempt < 20:
            raise ValueError("attempt must be in 0..19 (registration section 3.6)")
        ss = np.random.SeedSequence(
            entropy=self._entropy, spawn_key=(self.well_seed_id, code, attempt)
        )
        return np.random.Generator(np.random.PCG64(ss))


def _in(r: tuple[int, int], x: int) -> bool:
    return r[0] <= x <= r[1]


def development_streams(well_seed_id: int) -> WellStreams:
    """Streams of a development well. Only seed IDs 0-999 are accepted."""
    if isinstance(well_seed_id, bool) or int(well_seed_id) != well_seed_id:
        raise ValueError("well_seed_id must be an integer")
    if not _in(DEV_SEED_RANGE, int(well_seed_id)):
        raise ValueError(
            "development wells use seed IDs 0-999 only; evaluation seed IDs need the owner's "
            "key and a separate execution approval"
        )
    return WellStreams(int(well_seed_id), DEV_ENTROPY, "development")


def load_evaluation_entropy(gate: str, *, env: dict[str, str] | None = None) -> int:
    """Read the key named by ``PUMPGUARD_EVAL_KEY_FILE`` and check its registered hash.

    Returns the entropy integer. Raises :class:`EvaluationKeyError` (whose message never
    contains key material) on any problem. The caller must not log the return value.
    """
    if gate not in REGISTERED_KEY_SHA256:
        raise EvaluationKeyError(f"unknown gate {gate!r}")
    env = dict(os.environ) if env is None else env
    path = env.get(KEY_ENV_VAR)
    if not path:
        raise EvaluationKeyError(f"{KEY_ENV_VAR} is not set")
    p = Path(path)
    if not p.is_file():
        raise EvaluationKeyError(f"{KEY_ENV_VAR} does not name a file")
    raw = p.read_bytes()
    if len(raw) != 32:
        raise EvaluationKeyError("key file must hold exactly 32 raw bytes")
    if hashlib.sha256(raw).hexdigest() != REGISTERED_KEY_SHA256[gate]:
        raise EvaluationKeyError(f"key hash check: FAIL for {gate}")
    return int.from_bytes(raw, "big")


def evaluation_streams(gate: str, well_seed_id: int, entropy: int) -> WellStreams:
    """Streams of an evaluation well. The seed ID must lie in the gate's registered range.

    ``entropy`` must come from :func:`load_evaluation_entropy`. Calling this is an
    evaluation run and needs the owner's separate execution approval.
    """
    lo, hi = _GATE_RANGES[gate]
    if not lo <= int(well_seed_id) <= hi:
        raise ValueError(f"{gate} seed IDs are {lo}-{hi}")
    return WellStreams(int(well_seed_id), int(entropy), gate)
