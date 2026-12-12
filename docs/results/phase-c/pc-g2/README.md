# v0.6 Phase C, PC-G2: development freeze evidence

> **Synthetic only, development seeds only** (public development entropy, seed IDs 0–999). No
> evaluation seed ID was generated and no evaluation key was requested or read. Not evidence of
> real ESP diagnostic accuracy, field reliability or safe industrial operation.

The decisions and their reading are in the freeze record,
[`v06-phase-c-pc-g2-freeze.md`](../../../research/v06-phase-c-pc-g2-freeze.md) (D-45, Proposed).

All files were produced from commit `6bc2ecc` with a clean working tree (Linux, Python 3.13.18,
NumPy 2.5.3, SciPy 1.18.1, mpmath 1.4.1, 4 workers). Re-running gives identical results apart
from timings.

| File | Script | Content | SHA-256 |
|---|---|---|---|
| `generation_summary.json` | `scripts/phasec/pc_g2_generation.py` | T_mon rule on R0 wells 0–99; per-cell acceptance, generation failures, N, rejections, events, timing | `818d8dc8…4840` |
| `precision_summary.json` | `scripts/phasec/pc_g2_precision.py --t-mon 548` | Development half-widths of the primary statistics, false-alert rates, paired contrasts, compute time | `77993c41…4a52` |
| `identifiability_summary.json` | `scripts/phasec/pc_g2_identifiability.py --t-mon 548` | Ranks, Fisher/CRLB, profiles, P3.1–P3.3 | `fc774b56…7941` |
| `identifiability_detail.json` | same | Every Jacobian, singular values, null-space basis and profile | `614e8896…7798` |
| `identifiability_verifier.json` | `scripts/phasec/verify_identifiability.py` (I-B, run by the script above with `python -I`) | I-A vs I-B agreement, 50-digit structural ranks | `234aab08…2f16` |

Reproduce (from the repository root, with `pip install -e ".[dev]"`):

    python scripts/phasec/pc_g2_generation.py --out OUT
    python scripts/phasec/pc_g2_precision.py --t-mon 548 --out OUT
    python scripts/phasec/pc_g2_identifiability.py --t-mon 548 --out OUT

**Closure (2026-12-12):** PC-G2 closed under D-45 after owner acceptance (21:08Z), the merge of PR #50
(`987d703`) and CI run 49028031959 passing on Linux, Windows and arm64 macOS.
