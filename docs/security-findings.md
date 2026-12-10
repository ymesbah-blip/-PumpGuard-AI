# Static-analysis security findings: disposition

This page records what was decided about each security finding reported by a static scan of
the repository, and why. Every entry was checked against the source by hand; none was
suppressed to raise a score.

## Scan

| Item | Value |
|---|---|
| Tool | `desloppify` 1.0 (PyPI), which runs `bandit` for its security detector |
| Command | `desloppify scan --no-badge` (default `full` profile, language auto-detected: Python) |
| Scanned commit | `d5f8965` (main), on a temporary copy so that no scan state entered the repository |
| Date | 2026-12-10 |
| Result | 15 security findings: 14 low, 1 medium confidence; no high |

## Summary

| Finding | Where | Count | Disposition |
|---|---|---|---|
| B101 `assert` used for a runtime check | `baselines.py`, `cli.py`, `twin/phde.py` | 3 | **Fixed** (explicit exceptions) |
| B404 / B603 / B607 `subprocess` running `git` | `bandselect/_run.py` | 5 | **Accepted, not changed** (frozen code) |
| B404 / B603 / B607 `subprocess` running `git` | `scripts/protocol/run_synthetic_controls.py` | 3 | **Accepted, not changed** (frozen code) |
| B404 / B603 / B607 `subprocess` running `git` | `scripts/protocol/diagnostic_94.py` | 3 | **Accepted, not changed** (frozen code) |
| B310 `urlopen` with a non-literal URL | `datasets/paderborn_fetch.py` | 1 | **Accepted** (URL is a fixed https constant) |

## Details

### B101: `assert` (3, fixed)

`assert` statements are removed when Python runs with `-O`, so they must not be the only guard
of program logic. All three guarded internal invariants that cannot be broken through the
public API today:

- `SingleFeatureThreshold.fit` (`src/pumpguard/baselines.py`): the constructor already rejects
  an empty feature list, so the loop always produces a best feature.
- `PhdeEngine._bearing_trend` (`src/pumpguard/twin/phde.py`): only called after damage onset
  has been detected.
- `_cmd_bearing` (`src/pumpguard/cli.py`): the `bearing` sub-command always defaults to the
  6205 preset.

Each was replaced by an explicit check that raises `RuntimeError` (internal invariants) or
`ValueError` (CLI handler, which `main()` reports as a clean `pumpguard: error:` message).
Behaviour on every reachable path is unchanged; the checks now also hold under `python -O`.
A test for each was added.

### B404 / B603 / B607: `git` through `subprocess` (11, not changed)

All 11 findings are the same pattern: `subprocess.run(["git", ...])` with a fixed argument
list, no shell, and no user-supplied input. Bandit flags the import (B404), any subprocess call
(B603) and the use of `git` from `PATH` rather than an absolute path (B607). These calls only
record provenance (commit id, dirty state, whether `bandselect/` changed since the G1 merge).
There is no injection risk.

These files are **frozen** and were deliberately not edited:

- `src/pumpguard/bandselect/` is the band-selection implementation that produced the G6
  result; it is byte-identical to the tag `v0.5-g6-run`. (The provenance flag
  `bandselect_unchanged_since_G1_merge` written by `run_synthetic_controls.py` compares the
  whole folder with the G1 merge. It was `true` for the archived G4a, G4b and G5 runs, but
  the folder has had additive changes since then, so a new run would record `false` whether
  or not this cleanup is applied.)
- `scripts/protocol/` holds the scripts that produced the archived G2 to G6 evidence.

#### Which `git` calls have a timeout

A robustness point, not a security issue: a `git` process that hangs would block the caller.

| Call site | Command | Timeout |
|---|---|---|
| `bandselect/_run.py`, `git_commit()` | `git rev-parse HEAD` | **none** |
| `bandselect/_run.py`, `git_commit()` | `git status --porcelain --untracked-files=no` | **none** |
| `scripts/protocol/run_synthetic_controls.py`, `_provenance()` | `git diff --quiet <G1 merge> HEAD -- src/pumpguard/bandselect` | **none** |
| `scripts/protocol/diagnostic_94.py`, `_git()` | `git <args>` | `timeout=30` (already present) |

The three calls without a timeout are recorded here for a future protocol revision and are
not changed, because both files are frozen.

### B310: `urllib.request.urlopen` (1, accepted)

`_http_opener` in `src/pumpguard/datasets/paderborn_fetch.py` only opens URLs built from the
hard-coded constant `ZENODO_URL = "https://zenodo.org/records/15845309"` and archive names
from the package's own manifest, so a `file:` or custom scheme cannot reach it. The call has a
60 s timeout. Every downloaded archive is compared with the MD5 checksum published for it
in the manifest before it is accepted, and its SHA-256 is recorded.

MD5 here is an **integrity check** against the published checksums: it detects truncated or
corrupted downloads. It is **not** a strong cryptographic guarantee of authenticity, because
MD5 is not collision-resistant and the checksums come from the same source as the data.
Authenticity rests on HTTPS to the dataset's Zenodo record. No change.
