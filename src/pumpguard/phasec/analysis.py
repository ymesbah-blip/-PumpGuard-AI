"""Phase C cell statistics and decisions (registration sections 7, 8 and 9).

:func:`analyse` takes every generated well record of an evaluation (valid, generation
failure or N), computes the per-well metrics of :mod:`.scoring` for every arm, draws one
well-level resample matrix per cell (cell-table order, one generator), decides the four
primary hypotheses at 99 % with 20,000 resamples, and reports everything else
descriptively at 95 % with the first 2,000 rows of the same matrices.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import numpy as np

from .scoring import (
    BINS,
    CAUSES_WITHOUT_FORECAST,
    ENGINES,
    HORIZONS,
    STAGE_BASIS,
    STAGES,
    brier_decomposition,
    dcal_bins,
    decide_h11,
    decide_h13,
    decide_h41,
    interval_summary,
    paired_binary,
    ratio_resample,
    well_metrics,
)
from .stats import clopper_pearson

__all__ = ["analyse"]

N_DESCRIPTIVE = 2000
MISMATCH_SIGNS = ("a_h", "a_q", "u_pi", "u_f", "g_rho")
MECH_D_M1 = ("R0", "P2", "W2", "F2", "H3")


def _mean_resample(vals: np.ndarray, idx: np.ndarray) -> np.ndarray:
    """Mean of the non-NaN values of each resample; NaN if none."""
    v = vals[idx]
    ok = np.isfinite(v)
    cnt = ok.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        res: np.ndarray = np.where(
            cnt > 0, np.where(ok, v, 0).sum(axis=1) / np.maximum(cnt, 1), np.nan
        )
    return res


def _arr(units: Sequence[Any], key: str, cond: str | None = None) -> np.ndarray:
    return np.array(
        [
            np.nan if u[key] is None or (cond is not None and not u[cond]) else float(u[key])
            for u in units
        ],
        dtype=float,
    )


def _ci(vals: np.ndarray, idx: np.ndarray, levels: Sequence[float] = (0.95,)) -> dict[str, Any]:
    point_v = vals[np.isfinite(vals)]
    point = float(point_v.mean()) if point_v.size else None
    return interval_summary(_mean_resample(vals, idx), point, levels)


def _pooled(per_well: list[list[dict[str, Any]]], idx: np.ndarray, h: int) -> dict[str, Any]:
    """Assessment-pooled calibration of p_h: CITL (observed - mean p) and per-bin values,
    with bin support (>= 30 assessments from >= 10 wells)."""
    n_w = len(per_well)
    sp, sy, cnt = np.zeros(n_w), np.zeros(n_w), np.zeros(n_w)
    nb = len(BINS) - 1
    bp, by, bc = np.zeros((nb, n_w)), np.zeros((nb, n_w)), np.zeros((nb, n_w))
    allp, ally = [], []
    for i, rows in enumerate(per_well):
        for r in rows:
            p, y = r["p"][h], r["y"][h]
            sp[i] += p
            sy[i] += y
            cnt[i] += 1
            k = min(int(np.searchsorted(BINS, p, side="right")) - 1, nb - 1)
            bp[k, i] += p
            by[k, i] += y
            bc[k, i] += 1
            allp.append(p)
            ally.append(y)
    citl_rs = ratio_resample(sy, cnt, idx) - ratio_resample(sp, cnt, idx)
    tot = cnt.sum()
    out: dict[str, Any] = {
        "assessments": int(tot),
        "citl": interval_summary(
            citl_rs, (sy.sum() - sp.sum()) / tot if tot else None, (0.95, 0.99)
        ),
        "decomposition": brier_decomposition(np.array(allp), np.array(ally)),
        "bins": [],
    }
    for k in range(nb):
        n_k, wells_k = int(bc[k].sum()), int((bc[k] > 0).sum())
        b: dict[str, Any] = {
            "bin": [BINS[k], BINS[k + 1]],
            "n": n_k,
            "wells": wells_k,
            "supported": n_k >= 30 and wells_k >= 10,
        }
        if n_k:
            rs = ratio_resample(by[k], bc[k], idx) - ratio_resample(bp[k], bc[k], idx)
            b["obs_minus_pred"] = interval_summary(
                rs, (by[k].sum() - bp[k].sum()) / n_k, (0.95, 0.99)
            )
        out["bins"].append(b)
    sup = [b for b in out["bins"] if b["supported"]]
    regions = {0 if b["bin"][0] < 0.15 else 1 if b["bin"][0] < 0.5 else 2 for b in sup}
    out["supported_bins"] = len(sup)
    out["support_condition_met"] = len(sup) >= 3 and len(regions) >= 2
    return out


def _rul_summary(
    per_well: list[list[dict[str, Any]]], idx: np.ndarray, rng_dcal: np.random.Generator
) -> dict[str, Any]:
    rows = [r for rs in per_well for r in rs]
    out: dict[str, Any] = {"assessments": len(rows)}
    out["brier"] = {h: _pooled(per_well, idx, h) for h in HORIZONS}
    for c in ("F1", "F2"):
        p = np.array([r["p_cause"][c][365] for r in rows])
        y = np.array([r["y_cause"][c][365] for r in rows])
        out[f"cause_{c}_brier_365"] = float(np.mean((p - y) ** 2)) if rows else None
        out[f"cause_{c}_mean_p_365"] = float(p.mean()) if rows else None
        out[f"cause_{c}_obs_365"] = float(y.mean()) if rows else None
    for c in CAUSES_WITHOUT_FORECAST:  # kept in every all-cause outcome above
        out[f"cause_{c}_forecast"] = "unavailable (no advisor failure mode)"
        out[f"cause_{c}_obs_365"] = (
            float(
                np.mean(
                    [
                        r["t_obs"] is not None and r["t_obs"] <= 365 and c in r["causes"]
                        for r in rows
                    ]
                )
            )
            if rows
            else None
        )
    out["dcal"] = dcal_bins(rows, rng_dcal)
    fin = [r for r in rows if not r["interval"]["open"]]
    opn = [r for r in rows if r["interval"]["open"]]
    for name, rs in (("finite", fin), ("open", opn)):
        sc = [r["score"] for r in rs]
        scored = [s for s in sc if s != "unscorable"]
        out[f"coverage_{name}"] = {
            "n": len(rs),
            "scored": len(scored),
            "unscorable": len(sc) - len(scored),
            "coverage": (sum(s == "covered" for s in scored) / len(scored)) if scored else None,
        }
    out["finite_width_mean"] = (
        float(np.mean([r["interval"]["q90"] - r["interval"]["q10"] for r in fin])) if fin else None
    )
    ex = [r for r in rows if r["t_obs"] is not None or r["censor_c"] >= 365]
    out["lower_quantile"] = {
        "n": len(ex),
        "exceedance": float(np.mean([r["below_q10"] for r in ex])) if ex else None,
        "mean_m10": float(np.mean([r["interval"]["m10"] for r in ex])) if ex else None,
    }
    iss = [r["interval_score"] for r in rows if "interval_score" in r]
    out["interval_score_finite_observed"] = {
        "n": len(iss),
        "mean": float(np.mean(iss)) if iss else None,
    }
    strata = {}
    for st in STAGES:
        rs = [r for r in rows if r["stage"] == st]
        sc = [r["score"] for r in rs if r["score"] != "unscorable"]
        strata[st] = {
            "n": len(rs),
            "coverage": sum(s == "covered" for s in sc) / len(sc) if sc else None,
            "exceedance": float(np.mean([r["below_q10"] for r in rs])) if rs else None,
            "mean_m10": float(np.mean([r["interval"]["m10"] for r in rs])) if rs else None,
            "brier_365": float(np.mean([(r["p"][365] - r["y"][365]) ** 2 for r in rs]))
            if rs
            else None,
        }
    out["stage_strata"] = strata
    return out


def _availability(wm: list[dict[str, Any]], e: str) -> dict[str, int]:
    due = sum(len(u[e]["assessments"]) for u in wm)
    av = sum(r["available"] for u in wm for r in u[e]["assessments"])
    return {"eligible": due, "available": av, "missing": due - av}


def analyse(
    records: dict[str, list[dict[str, Any]]],
    arms: Sequence[str],
    *,
    registered_counts: dict[str, int],
    n_boot: int = 20000,
    boot_seed: int = 20261218,
    dcal_seed: int = 20261220,
) -> dict[str, Any]:
    """Every statistic of the evaluation. ``records`` maps cell (table order) -> records."""
    rng = np.random.default_rng(boot_seed)
    rng_dcal = np.random.default_rng(dcal_seed)
    cells = list(records)
    status: dict[str, Any] = {}
    valid: dict[str, list[dict[str, Any]]] = {}
    for c in cells:
        rs = records[c]
        n_reg = registered_counts[c]
        gf = sum(r["status"] == "generation_failure" for r in rs)
        nf = sum(r["status"] == "numerical_failure" for r in rs)
        valid[c] = [r for r in rs if r["status"] == "valid"]
        status[c] = {
            "registered": n_reg,
            "generated": len(rs),
            "generation_failures": gf,
            "numerical_failures": nf,
            "valid": len(valid[c]),
            "successfully_generated": len(rs) - gf,
            # registration 3.6: generation failures over the registered well count
            "generation_failure_over_1pct": gf > 0.01 * n_reg,
            # registration 3.5: N over the successfully generated wells
            "numerical_failure_over_1pct": nf > 0.01 * (len(rs) - gf),
        }
    # one resample matrix per cell, cell-table order, one generator
    idx = {c: rng.integers(0, max(len(valid[c]), 1), size=(n_boot, len(valid[c]))) for c in cells}
    idx_d = {c: m[:N_DESCRIPTIVE] for c, m in idx.items()}
    wm = {c: {a: [well_metrics(r, a) for r in valid[c]] for a in arms} for c in cells}

    out: dict[str, Any] = {"status": status, "resamples": n_boot, "descriptive_rows": N_DESCRIPTIVE}
    prim: dict[str, Any] = {}

    def gen_bad(c: str) -> bool:
        return bool(status[c]["generation_failure_over_1pct"])

    def n_bad(c: str) -> bool:
        return bool(status[c]["numerical_failure_over_1pct"])

    def failure_rule(d: dict[str, Any], cs: Sequence[str], continuous: bool) -> dict[str, Any]:
        """Registration 3.5/3.6. Generation failures over 1 %: inconclusive. N over 1 %:
        inconclusive unless the 7.5 sensitivity leaves the decision unchanged; continuous
        metrics have no registered imputation, so for them N over 1 % is inconclusive."""
        if any(gen_bad(c) for c in cs):
            return {
                "decision": "inconclusive",
                "reason": "generation failures over 1 %",
                "would_be": d,
            }
        if continuous and any(n_bad(c) for c in cs):
            return {
                "decision": "inconclusive",
                "reason": "numerical failures over 1 % (no registered imputation for a "
                "continuous metric)",
                "would_be": d,
            }
        return d

    def counts(c: str, vals: np.ndarray | None = None) -> dict[str, Any]:
        st = status[c]
        keys = (
            "registered",
            "generated",
            "generation_failures",
            "successfully_generated",
            "numerical_failures",
            "valid",
        )
        out_c = {k: st[k] for k in keys}
        if vals is not None:
            out_c["scored"] = int(np.isfinite(vals).sum())
            out_c["valid_but_undefined"] = int(st["valid"] - out_c["scored"])
        return out_c

    # H1.1-PHDE: P2, A-def. Complete case over eligible wells; ineligible and undefined
    # wells are counted and reported, never imputed.
    if "P2" in cells and "A-def" in arms:
        u = [m["phde"] for m in wm["P2"]["A-def"]]
        vals = _arr(u, "h11_mean", "h11_eligible")
        ci = _ci(vals, idx["P2"], (0.95, 0.99))
        d = failure_rule(decide_h11(ci), ["P2"], continuous=True)
        n_inel = sum(not v["h11_eligible"] for v in u)
        prim["H1.1-PHDE"] = {
            "counts": {
                **counts("P2", vals),
                "eligible": int(np.isfinite(vals).sum()),
                "ineligible": n_inel,
                "ineligible_with_values": sum(
                    (not v["h11_eligible"]) and v["h11_mean"] is not None for v in u
                ),
            },
            "missing_data": "complete case over eligible valid wells; N excluded and counted",
            "interval": ci,
            **d,
            "ineligible_wells_mean": _ci(
                np.array(
                    [
                        np.nan if v["h11_eligible"] or v["h11_mean"] is None else v["h11_mean"]
                        for v in u
                    ],
                    dtype=float,
                ),
                idx_d["P2"],
            ),
        }
    # H1.3: N2, A-def. Complete case on valid wells; 7.5 event / no-event imputation of
    # the N wells; the decision stands only if all three agree.
    if "N2" in cells and "A-def" in arms:
        n_missing = status["N2"]["numerical_failures"]
        for e, key in (("phde", "H1.3-PHDE"), ("kalman", "H1.3-Kalman")):
            u = [m[e] for m in wm["N2"]["A-def"]]
            x, n = sum(v["false_alert"] for v in u), len(u)
            cc = decide_h13(x, n)
            sens = {
                "event_imputation": decide_h13(x + n_missing, n + n_missing),
                "no_event_imputation": decide_h13(x, n + n_missing),
            }
            agree = {k: v["decision"] == cc["decision"] for k, v in sens.items()}
            d = dict(cc)
            if not all(agree.values()):
                d = {
                    **cc,
                    "decision": "inconclusive",
                    "would_be": cc["decision"],
                    "reason": "missing-outcome sensitivity changes the decision",
                }
            if n == 0:
                d = {"decision": "inconclusive", "reason": "no valid wells"}
            d = failure_rule(d, ["N2"], continuous=False)
            prim[key] = {
                **d,
                "complete_case": cc,
                "sensitivity_7_5": sens,
                "sensitivity_agrees_with_complete_case": agree,
                "counts": counts("N2"),
                "missing_wells": n_missing,
                "exposure_lt_90": sum(m["exposure_days"] < 90 for m in wm["N2"]["A-def"]),
                "false_alert_04": sum(v["false_alert_04"] for v in u),
            }
    # H4.1-PHDE: MAE(P2) - MAE(R0), A-def, cells resampled independently; complete case
    if {"P2", "R0"} <= set(cells) and "A-def" in arms:
        mae_p2 = _arr([m["phde"] for m in wm["P2"]["A-def"]], "mae_wref")
        mae_r0 = _arr([m["phde"] for m in wm["R0"]["A-def"]], "mae_wref")
        diff = _mean_resample(mae_p2, idx["P2"]) - _mean_resample(mae_r0, idx["R0"])
        fin_p2, fin_r0 = mae_p2[np.isfinite(mae_p2)], mae_r0[np.isfinite(mae_r0)]
        point = float(fin_p2.mean() - fin_r0.mean()) if fin_p2.size and fin_r0.size else None
        ci = interval_summary(diff, point, (0.95, 0.99))
        d = failure_rule(decide_h41(ci), ["P2", "R0"], continuous=True)
        prim["H4.1-PHDE"] = {
            "interval": ci,
            **d,
            "counts": {"P2": counts("P2", mae_p2), "R0": counts("R0", mae_r0)},
            "missing_data": "complete case over valid wells with a defined MAE; N excluded "
            "and counted",
        }
    out["primary"] = prim
    out["field_availability"] = _field_availability(wm, cells, arms)

    # ------------------------------------------------------------ descriptive (95 %)
    desc: dict[str, Any] = {}
    for c in cells:
        cd: dict[str, Any] = {}
        for a in arms:
            ad: dict[str, Any] = {}
            for e in ENGINES:
                u = [m[e] for m in wm[c][a]]
                per_well_rows = [
                    [r for r in v["assessments"] if r["available"] and "p" in r] for v in u
                ]
                ed: dict[str, Any] = {
                    "availability": _availability(wm[c][a], e),
                    **{
                        k: _ci(_arr(u, k), idx_d[c])
                        for k in (
                            "mae_wref",
                            "rmse_wref",
                            "bias_wref",
                            "mae_dtot",
                            "rmse_dtot",
                            "bias_dtot",
                            "bearing_mae_after_onset",
                        )
                    },
                    "abs_bias_wref": _ci(np.abs(_arr(u, "bias_wref")), idx_d[c]),
                    "false_alert": _binary(u, "false_alert"),
                    "false_alert_04": _binary(u, "false_alert_04"),
                    "any_alert": _binary(u, "any_alert"),
                    "sensor_flag": _binary(u, "sensor_flag"),
                    "rul": _rul_summary(per_well_rows, idx_d[c], rng_dcal),
                }
                ed["bias_wref_by_sign"] = _bias_strata(valid[c], u)
                ad[e] = ed
            ad["phde_detection_delay"] = _detection_summary(wm[c][a])
            ad["exposure_lt_90"] = sum(m["exposure_days"] < 90 for m in wm[c][a])
            cd[a] = ad
        desc[c] = cd
    out["descriptive"] = desc
    out["secondary"] = _secondary(cells, arms, wm, valid, idx_d)
    return out


def _binary(u: Sequence[dict[str, Any]], key: str) -> dict[str, Any]:
    x, n = sum(bool(v[key]) for v in u), len(u)
    return {
        "x": x,
        "n": n,
        "rate": x / n if n else None,
        "cp95": clopper_pearson(x, n, 0.95) if n else None,
    }


def _bias_strata(recs: Sequence[dict[str, Any]], u: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Signed bias of (w_hat - w_ref), only beside MAE, stratified by the sign of delta_ref
    and of each mismatch draw (registration 7.2)."""
    out: dict[str, Any] = {}
    for key in ("delta_ref", *MISMATCH_SIGNS):
        groups: dict[str, list[float]] = {"neg": [], "zero": [], "pos": []}
        for r, v in zip(recs, u, strict=True):
            val = r["delta_ref"] if key == "delta_ref" else (r["params"] or {}).get(key)
            if v["bias_wref"] is None or val is None:
                continue
            g = "zero" if val == 0 else "pos" if val > 0 else "neg"
            groups[g].append(v["bias_wref"])
        out[key] = {
            g: {"n": len(x), "mean": float(np.mean(x)) if x else None} for g, x in groups.items()
        }
    return out


def _secondary(
    cells: list[str],
    arms: Sequence[str],
    wm: dict[str, Any],
    valid: dict[str, list[dict[str, Any]]],
    idx: dict[str, np.ndarray],
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    # H1.2: sensor-flag rate over W0 (= R0) .. W3, A-def, and flags before wear bias
    wcells: list[str] = [x for x in ("R0", "W1", "W2", "W3") if x in cells]
    if "A-def" in arms and wcells:
        rates = {}
        for c in wcells:
            r = {}
            for e in ENGINES:
                u = [m[e] for m in wm[c]["A-def"]]
                before = sum(
                    1
                    for v in u
                    if v["first_flag_day"] is not None
                    and (v["first_bias_day"] is None or v["first_flag_day"] < v["first_bias_day"])
                )
                r[e] = {**_binary(u, "sensor_flag"), "flag_before_wear_bias": before}
            rates["W0" if c == "R0" else c] = r
        out["H1.2"] = {
            "rates": rates,
            "monotonic": {
                e: all(
                    (rates[a][e]["rate"] or 0) <= (rates[b][e]["rate"] or 0)
                    for a, b in zip(list(rates)[:-1], list(rates)[1:], strict=True)
                )
                for e in ENGINES
            },
        }
    # H2.1: Kalman's wear-MAE advantage in R0 (M0) vs H3 (D-H3), A-def
    if {"R0", "H3"} <= set(cells) and "A-def" in arms:

        def adv(c: str) -> np.ndarray:
            p = _arr([m["phde"] for m in wm[c]["A-def"]], "mae_wref")
            k = _arr([m["kalman"] for m in wm[c]["A-def"]], "mae_wref")
            res: np.ndarray = p - k
            return res

        r0, h3 = adv("R0"), adv("H3")
        rs = _mean_resample(h3, idx["H3"]) - _mean_resample(r0, idx["R0"])
        out["H2.1"] = {
            "advantage_R0": _ci(r0, idx["R0"]),
            "advantage_H3": _ci(h3, idx["H3"]),
            "change_H3_minus_R0": interval_summary(
                rs, float(np.nanmean(h3) - np.nanmean(r0)), (0.95,)
            ),
        }
    # H2.2: D-M2 lower-quantile exceedance error by stage, both signs (B2, A-def)
    if "B2" in cells and "A-def" in arms:
        st = {}
        for e in ENGINES:
            rows = [r for m in wm["B2"]["A-def"] for r in m[e]["assessments"] if "p" in r]
            st[e] = {
                s or "all": _exceed(rows, s)
                for s in ("pre_onset", "post_onset_undetected", "post_detection", None)
            }
        out["H2.2"] = st
    # H5.1: post-detection z for PHDE, D-M1 cells, every arm
    h51 = {}
    for c in [x for x in MECH_D_M1 if x in cells]:
        for a in arms:
            z, clipped, excluded, n_src_prior = [], 0, 0, 0
            for rec, m in zip(valid[c], wm[c][a], strict=True):
                lam = rec["true_growth"]
                for r in m["phde"]["assessments"]:
                    if r.get("stage") != "post_detection" or "p" not in r:
                        continue
                    if r["growth_source"] != "trend":
                        n_src_prior += 1
                        continue
                    sd, g = r["growth_sd"], r["growth"]
                    if r["growth_clipped"]:
                        clipped += 1
                    if (
                        sd is None
                        or g is None
                        or not math.isfinite(sd)
                        or sd <= 0
                        or r["growth_clipped"]
                    ):
                        excluded += 1
                        continue
                    z.append((lam - g) / sd)
            h51[f"{c} {a}"] = {
                "n": len(z),
                "sd_z": float(np.std(z, ddof=1)) if len(z) > 1 else None,
                "clipped": clipped,
                "excluded": excluded,
                "growth_source_prior": n_src_prior,
            }
    out["H5.1"] = h51
    # paired arm contrasts within each cell (prior grid and oracle), PHDE and Kalman
    pairs = {}
    for c in cells:
        for ref, other in (
            ("A-def", "A-orc"),
            ("A-match", "A-0.5"),
            ("A-match", "A-2"),
            ("A-def", "A-match"),
        ):
            if ref not in arms or other not in arms:
                continue
            for e in ENGINES:
                mae_o = _arr([m[e] for m in wm[c][other]], "mae_wref")
                mae_r = _arr([m[e] for m in wm[c][ref]], "mae_wref")
                fa = [m[e]["false_alert"] for m in wm[c][other]]
                fb = [m[e]["false_alert"] for m in wm[c][ref]]
                pairs[f"{c} {e} {other} - {ref}"] = {
                    "mae_wref": _ci(mae_o - mae_r, idx[c]),
                    "brier_365_joint": _joint_brier(wm[c][other], wm[c][ref], e),
                    "false_alert": paired_binary(fa, fb, 0.95) if fa else None,
                }
    out["arm_contrasts"] = pairs
    return out


def _detection_summary(ms: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Conditional PHDE detection delay, with every well accounted for (choice 9)."""
    onset = [m for m in ms if m["onset_day"] is not None and not m.get("no_mechanical_onset")]
    in_window = [m for m in onset if m["onset_day"] <= m["exposure_days"]]
    det = [
        m
        for m in in_window
        if m["phde_detection_day"] is not None and m["phde_detection_day"] >= m["onset_day"]
    ]
    delays = [m["phde_detection_day"] - m["onset_day"] for m in det]
    return {
        "valid_wells": len(ms),
        "no_mechanical_onset": sum(bool(m.get("no_mechanical_onset")) for m in ms),
        "onset_after_monitoring": len(onset) - len(in_window),
        "onset_in_monitoring": len(in_window),
        "detected_after_onset": len(det),
        "premature_detection": sum(
            m["phde_detection_day"] is not None and m["phde_detection_day"] < m["onset_day"]
            for m in onset
        ),
        "undetected_after_onset": sum(m["phde_detection_day"] is None for m in in_window),
        "delay_n": len(delays),
        "delay_median": float(np.median(delays)) if delays else None,
        "delay_mean": float(np.mean(delays)) if delays else None,
        "note": "delay is conditional on detection on or after onset",
    }


GROWTH_FIELDS = ("growth", "growth_sd", "growth_source", "growth_clipped", "onset_window_days")


def _field_availability(
    wm: dict[str, Any], cells: Sequence[str], arms: Sequence[str]
) -> dict[str, Any]:
    """Registration 7.4 / 7.5: how often each growth and stage field is present on available
    assessments, per engine. A field never present is NOT VERIFIED (never reconstructed)."""
    out: dict[str, Any] = {}
    for e in ENGINES:
        rows = [
            r
            for c in cells
            for a in arms
            for m in wm[c][a]
            for r in m[e]["assessments"]
            if "p" in r
        ]
        fe: dict[str, Any] = {"available_assessments": len(rows)}
        for f in (*GROWTH_FIELDS, "stage"):
            k = sum(r.get(f) is not None for r in rows)
            fe[f] = {
                "present": k,
                "status": "NOT VERIFIED"
                if k == 0
                else "present on every assessment"
                if k == len(rows)
                else "partial",
            }
        out[e] = fe
    wells = [m for c in cells for m in wm[c][arms[0]]] if arms else []
    out["truth"] = {
        "valid_wells": len(wells),
        "true_onset_day_present": sum(m["onset_day"] is not None for m in wells),
        "true_growth_and_b": "archived per well (true_growth, truth_days.b)",
    }
    out["stage_basis"] = STAGE_BASIS
    out["cause_specific_forecast_unavailable"] = list(CAUSES_WITHOUT_FORECAST)
    return out


def _exceed(rows: list[dict[str, Any]], stage: str | None) -> dict[str, Any]:
    rs = [r for r in rows if stage is None or r["stage"] == stage]
    if not rs:
        return {"n": 0}
    ex = float(np.mean([r["below_q10"] for r in rs]))
    m10 = float(np.mean([r["interval"]["m10"] for r in rs]))
    return {"n": len(rs), "exceedance": ex, "mean_m10": m10, "error": ex - m10}


def _joint_brier(a: list[dict[str, Any]], b: list[dict[str, Any]], e: str) -> dict[str, Any]:
    """Brier(p_365) difference on assessments available in both arms (joint denominator)."""
    da, db = [], []
    for ma, mb in zip(a, b, strict=True):
        ra = {r["day"]: r for r in ma[e]["assessments"] if "p" in r}
        rb = {r["day"]: r for r in mb[e]["assessments"] if "p" in r}
        for d in sorted(set(ra) & set(rb)):
            da.append((ra[d]["p"][365] - ra[d]["y"][365]) ** 2)
            db.append((rb[d]["p"][365] - rb[d]["y"][365]) ** 2)
    if not da:
        return {"joint": 0}
    return {"joint": len(da), "difference": float(np.mean(da) - np.mean(db))}
