# PC-G4 candidate development evidence (development seeds only)

Synthetic development evidence (E1/E2). No PC-G4 evaluation well was generated; KEY-G4 is sealed.
Report: `docs/research/v06-phase-c-pc-g4-development.md`.

| File | Block | Code state | Arms |
|---|---|---|---|
| `design_d100_baseline_analysis.json.gz` | seeds 100–149, 50 wells/cell | frozen engines | A-def, A-match |
| `design_d100_cand1-4_v1_ungated_analysis.json.gz` | 100–149 | CAND-1..4 v1 (no SE gate, wear correction also in the advisor belief; uncommitted, superseded) | A-def, A-def+CAND-1..4 |
| `design_d100_cand1-4_analysis.json.gz` | 100–149 | CAND-1..4 v2 (= de48de5 for these four) | A-def, A-def+CAND-1..4 |
| `design_d100_window_variants_analysis.json.gz` | 100–149, R0 + B2 | CAND-3 variants V1 (accel_z 1), V2 (z 1, window 10 d, ≥5 points), V3 (z 0, 10 d, ≥5), V4 (z 0, 21 d, ≥7) | A-def, CAND-3, V1–V4 |
| `design_d100_curvature_variants_analysis.json.gz` | 100–149, R0 + B2 | curvature method, Q2/Q3/Q4 = accel_z 2/3/4 (Q3 = CAND-5) | A-def, CAND-3, Q2–Q4 |
| `selection_d500_*` | seeds 500–599, 100 wells/cell | **de48de5** (rebased as 40e7e87, identical `src/` tree e45bc8e), run once after the candidates were fixed | A-def, A-def+CAND-1..5 |
| `selection_r0.json` | selection | R0 guard differences (candidate − A-def, point), with the \|LQ − mean m10\| variant as `lqm` | |
| `target_bootstrap.json` | selection | **original, superseded (correction C-1):** coverage contrasts are 0 because of a wrong outcome-label filter; kept unchanged | |
| `target_bootstrap_v2.json` | selection | corrected paired well bootstrap (4,000, seed 20261216) from the archived selection outputs only: marginal and joint-finite contrasts, transitions (`scripts/target_bootstrap_v2.py`) | |

Command (selection): `PYTHONPATH=src python scripts/baseline.py 100 500 OUT
"A-def,A-def+CAND-1,A-def+CAND-2,A-def+CAND-3,A-def+CAND-4,A-def+CAND-5"`, then `select.py
OUT/analysis.json` and `boot.py`. Analysis bootstrap n = 2,000 (seed as registered; development
only). `boot.py` is kept in its corrected form (it produced neither file as committed; see C-1 in the
report). `sweep.py` is kept in its last (curvature) form; the window variants are listed above.

The per-well outputs of every block (about 340 MB) are kept outside the repository.
