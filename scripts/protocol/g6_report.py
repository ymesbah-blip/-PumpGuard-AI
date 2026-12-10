"""Figures, audit tables and post-hoc tables for the v0.5 G6 write-up.

Reads only the files the single G6 run exported (``docs/results/paderborn-real3-v0.5/G6/``)
and the frozen v0.4 results. It never reads Paderborn recordings, never refits a threshold or
reselects a band, and cannot change any G6 number: it recomputes the registered statistics from
the exported predictions (audit) and adds tables that are explicitly **post hoc** (designated
after the result was seen; descriptive only, no inferential claim).

    python scripts/protocol/g6_report.py            # writes figures/ and g6_audit_posthoc.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pumpguard.bandselect import (  # noqa: E402
    D0,
    apply_delta_rule,
    clopper_pearson,
    decide,
    load_frozen_protocol,
    marginal_interval,
    paired_bootstrap_delta,
    permutation_p_value,
    pick_band,
    reproducible_band,
)

REPO = Path(__file__).resolve().parents[2]
RESULTS = REPO / "docs/results/paderborn-real3-v0.5"
V04 = REPO / "docs/results/paderborn-real3/benchmark_results.json"
ARMS = ["V1", "C0", "R0", "V1-45", "V2", "VG"]
CONDITIONS = ["N09_M07_F10", "N15_M01_F10", "N15_M07_F04", "N15_M07_F10"]

# Reference categorical palette (validated pair: slot 1 blue, slot 2 orange), recessive inks.
BLUE, ORANGE, AQUA, GREY = "#257de0", "#f47230", "#00b894", "#8a8a8a"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
ARM_COLOR = {"V1": BLUE, "C0": ORANGE, "R0": GREY, "V1-45": GREY, "V2": GREY, "VG": AQUA}
SEQ = ["#ffffff", "#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]

plt.rcParams.update(
    {
        "font.size": 9,
        "axes.edgecolor": INK2,
        "axes.labelcolor": INK2,
        "xtick.color": INK2,
        "ytick.color": INK2,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.6,
        "axes.titlesize": 10,
        "axes.titlecolor": INK,
        "savefig.dpi": 200,
        "savefig.bbox": "tight",
    }
)
CAPTION = "Paderborn KAt real3, single G6 run, bearing test rig (not a pump). CC BY-NC 4.0."


def _ba(true3: np.ndarray, pred: np.ndarray) -> float:
    t, p = true3 != "healthy", pred != "healthy"
    return float(0.5 * (p[t].mean() + (~p[~t]).mean()))


def _cm(true3: np.ndarray, pred: np.ndarray) -> list[list[int]]:
    t, p = true3 != "healthy", pred != "healthy"
    return [[int((~t & ~p).sum()), int((~t & p).sum())], [int((t & ~p).sum()), int((t & p).sum())]]


def _caption(fig: plt.Figure, extra: str = "", y: float = -0.10) -> None:
    fig.text(0.01, y, (extra + "  " if extra else "") + CAPTION, fontsize=7, color=INK2)


def audit(g6: Path) -> dict[str, Any]:
    """Recompute every registered G6 statistic from the exported files."""
    protocol = load_frozen_protocol()
    r = json.loads((g6 / "results.json").read_text(encoding="utf-8"))
    op = pd.read_csv(g6 / "outer_predictions.csv", dtype=str)
    prim = op[op.operating_condition == protocol.primary_condition]
    lab, grp = prim.label.to_numpy(), prim.group_id.to_numpy()
    det = np.where(lab == "healthy", "healthy", "damaged")
    s1, s2 = protocol.statistic("S1_marginal_bootstrap"), protocol.statistic("S2_paired_bootstrap")
    out: dict[str, Any] = {"arms": {}}
    for arm in [*ARMS, "V1_delta0"]:
        pred = prim[f"pred_{arm}"].to_numpy()
        ci = marginal_interval(det, pred, grp, replicates=s1["replicates"], seed=s1["seed"])
        rep = r["arms"][arm]
        out["arms"][arm] = {
            "ba": _ba(lab, pred),
            "ba_equals_reported": _ba(lab, pred) == rep["balanced_accuracy"],
            "ci95_S1": list(ci),
            "ci_equals_reported": list(ci) == rep["ci95_S1"],
            "confusion_healthy_damaged": _cm(lab, pred),
        }
    s2r = paired_bootstrap_delta(
        lab != "healthy",
        prim["pred_V1"].to_numpy() != "healthy",
        prim["pred_C0"].to_numpy() != "healthy",
        grp, lab, replicates=s2["replicates"], seed=s2["seed"],
        per_class_draws=s2["per_class_draws"],
    )  # fmt: skip
    out["S2"] = {
        "delta_ba": s2r["delta_ba"],
        "ci95": s2r["ci95"],
        "equals_reported": s2r["ci95"] == r["primary"]["S2"]["ci95"]
        and s2r["delta_ba"] == r["primary"]["S2"]["delta_ba"],
    }
    null = pd.read_csv(g6 / "permutation_null.csv")
    obs = r["primary"]["S3"]["observed_ba"]
    p, k, n = permutation_p_value(null["ba"].to_numpy(), obs)
    fold_cols = null.filter(regex="^fold_K").to_numpy()
    out["S3"] = {
        "p": p, "k": k, "n": n, "clopper_pearson": list(clopper_pearson(k, n)),
        "equals_reported": (p, k, n) == (r["primary"]["S3"]["p"], r["primary"]["S3"]["k"],
                                         r["primary"]["S3"]["permutations_completed"]),
        "distinct_fold_assignments": int(pd.DataFrame(fold_cols).drop_duplicates().shape[0]),
        "every_fold_has_3_bearings": bool(
            all(np.bincount(row, minlength=5).tolist() == [3] * 5 for row in fold_cols)
        ),
        "null_mean": float(null.ba.mean()),
        "null_sd": float(null.ba.std(ddof=1)),
        "null_q95": float(null.ba.quantile(0.95)),
    }  # fmt: skip
    dec = decide(
        v1_ci_low=out["arms"]["V1"]["ci95_S1"][0], c0_ba=out["arms"]["C0"]["ba"],
        delta_ba=s2r["delta_ba"], delta_ci=s2r["ci95"], p_value=p, alpha=protocol.p2_alpha,
    )  # fmt: skip
    out["decision"] = {**dec, "equals_reported": dec == r["decision"]}
    sb = pd.read_csv(g6 / "selected_bands.csv")
    v1 = [(int(a), int(b)) for a, b in sb[sb.arm == "V1"][["f_lo_hz", "f_hi_hz"]].to_numpy()]
    out["R1"] = {**reproducible_band(v1), "equals_reported": reproducible_band(v1) == r["R1"]}
    ins = pd.read_csv(g6 / "inner_scores.csv")
    resel = []
    for fold in range(5):
        rows = ins[(ins.arm == "V1") & (ins.fold == fold)]
        sc = {
            (int(a), int(b)): float(s) for a, b, s in rows[["f_lo_hz", "f_hi_hz", "S"]].to_numpy()
        }
        resel.append(list(apply_delta_rule(sc, pick_band(sc), D0, protocol.delta)))
    out["V1_selection_from_inner_scores"] = {
        "bands": resel,
        "equals_exported": [tuple(b) for b in resel] == v1,
    }
    disjoint = True
    for arm in ["V1", "C0", "V1-45", "V2", "VG", "R0"]:
        for f in r["arms"][arm]["folds"]:
            tr, te = set(f["train_bearings"]), set(f["test_bearings"])
            disjoint &= not (tr & te) and len(tr | te) == 15
            for inner in f.get("inner_folds", []):
                v, t = set(inner["validation"]), set(inner["train"])
                disjoint &= (v | t) <= tr and not (v & te) and not (v & t)
    out["L2_L4_fold_records_disjoint"] = bool(disjoint)
    v04 = json.loads(V04.read_text(encoding="utf-8"))["results"]["tasks"]["detection"]
    env = next(x for x in v04 if x.get("baseline") == "envelope_rule")["per_condition"]
    out["R0_per_condition_equals_v04"] = r["arms"]["R0"]["per_condition"] == env
    out["commit"] = r["code"]["commit"]
    out["config_sha256"] = r["protocol"]["config_sha256"]
    out["amendment_sha256"] = r["protocol"]["amendment_sha256"]
    out["deviations"] = r["protocol"]["deviations"]
    return out


def posthoc(g6: Path) -> dict[str, Any]:
    """POST HOC (designated after the G6 result was seen). Descriptive only."""
    r = json.loads((g6 / "results.json").read_text(encoding="utf-8"))
    op = pd.read_csv(g6 / "outer_predictions.csv", dtype=str)
    prim = op[op.operating_condition == "N09_M07_F10"]
    fold_of = {b: int(k) for k, bs in r["outer_folds"].items() for b in bs}
    out: dict[str, Any] = {"designation": "post hoc, descriptive; no inferential claim"}
    # Per-bearing detection accuracy for every arm.
    per_bearing = []
    for b, g in prim.groupby("group_id"):
        row: dict[str, Any] = {
            "bearing": b,
            "label": g.label.iloc[0],
            "fold": fold_of[b],
            "n": len(g),
        }
        for arm in ARMS:
            pred = g[f"pred_{arm}"].to_numpy()
            row[arm] = float(((pred != "healthy") == (g.label.to_numpy() != "healthy")).mean())
        per_bearing.append(row)
    out["per_bearing_accuracy_900rpm"] = per_bearing
    # False negatives: where V1 misses damage, by class and by bearing.
    dmg = prim[prim.label != "healthy"]
    fn = dmg[dmg.pred_V1 == "healthy"]
    out["V1_false_negatives"] = {
        "total": int(len(fn)), "damaged": int(len(dmg)),
        "by_class": {c: [int((fn.label == c).sum()), int((dmg.label == c).sum())]
                     for c in ["outer", "inner"]},
        "bearings_missed_ge_90pct": sorted(
            b for b, g in dmg.groupby("group_id") if (g.pred_V1 == "healthy").mean() >= 0.9),
        "bearings_detected_ge_90pct": sorted(
            b for b, g in dmg.groupby("group_id") if (g.pred_V1 != "healthy").mean() >= 0.9),
    }  # fmt: skip
    # Per-fold BA (3 test bearings per fold: very noisy).
    per_fold = []
    for k, bs in r["outer_folds"].items():
        g = prim[prim.group_id.isin(bs)]
        per_fold.append({"fold": int(k), "bearings": bs, **{a: _ba(g.label.to_numpy(),
                         g[f"pred_{a}"].to_numpy()) for a in ["V1", "C0"]}})  # fmt: skip
    out["per_fold_ba_900rpm"] = per_fold
    # Segment-level agreement of V1 and C0.
    t = prim.label.to_numpy() != "healthy"
    v, c = prim.pred_V1.to_numpy() != "healthy", prim.pred_C0.to_numpy() != "healthy"
    out["V1_vs_C0_segments"] = {
        "both_correct": int(((v == t) & (c == t)).sum()),
        "only_V1_correct": int(((v == t) & (c != t)).sum()),
        "only_C0_correct": int(((v != t) & (c == t)).sum()),
        "both_wrong": int(((v != t) & (c != t)).sum()),
    }
    # Leave-one-bearing-out ΔBA (sensitivity to single bearings).
    lobo = {}
    for b in sorted(prim.group_id.unique()):
        g = prim[prim.group_id != b]
        lobo[b] = _ba(g.label.to_numpy(), g.pred_V1.to_numpy()) - _ba(
            g.label.to_numpy(), g.pred_C0.to_numpy()
        )
    out["leave_one_bearing_out_delta_ba"] = lobo
    # Operating-condition dependence (R0 = v0.4 rule; VG = pre-specified RQ4, descriptive).
    v04 = json.loads(V04.read_text(encoding="utf-8"))["results"]["tasks"]["detection"]
    out["per_condition_ba"] = {
        "R0_envelope_rule_v04": r["arms"]["R0"]["per_condition"],
        "VG": r["arms"]["VG"]["per_condition"],
        "single_feature_threshold_v04": next(
            x for x in v04 if x.get("baseline") == "single_feature_threshold")["per_condition"],
        "logistic_regression_v04": next(
            x for x in v04 if x.get("model") == "logistic_regression"
            or x.get("baseline") == "logistic_regression")["per_condition"],
    }  # fmt: skip
    vg_cond = {}
    for cond, g in op.groupby("operating_condition"):
        vg_cond[cond] = {
            "VG_cm": _cm(g.label.to_numpy(), g.pred_VG.to_numpy()),
            "R0_cm": _cm(g.label.to_numpy(), g.pred_R0.to_numpy()),
        }
    out["per_condition_confusion"] = vg_cond
    out["thresholds"] = pd.read_csv(g6 / "selected_bands.csv")[
        ["arm", "fold", "f_lo_hz", "f_hi_hz", "threshold"]].to_dict("records")  # fmt: skip
    return out


def figures(g6: Path, figdir: Path, ph: dict[str, Any], au: dict[str, Any]) -> list[Path]:
    r = json.loads((g6 / "results.json").read_text(encoding="utf-8"))
    figdir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []

    # 1. BA per arm with S1 intervals.
    fig, ax = plt.subplots(figsize=(5.2, 3.0))
    for i, arm in enumerate(ARMS):
        a = au["arms"][arm]
        ax.errorbar(a["ba"], i, xerr=[[a["ba"] - a["ci95_S1"][0]], [a["ci95_S1"][1] - a["ba"]]],
                    fmt="o", ms=6, color=ARM_COLOR[arm], ecolor=ARM_COLOR[arm], elinewidth=2,
                    capsize=0)  # fmt: skip
        ax.text(a["ci95_S1"][1] + 0.01, i, f"{a['ba']:.3f}", va="center", fontsize=8, color=INK)
    ax.axvline(0.5, color=INK2, lw=1, ls="--")
    ax.text(0.5, -0.55, " chance 0.5", fontsize=7, color=INK2)
    ax.set_yticks(range(len(ARMS)), ["V1 (primary)", "C0 (control)", "R0 (v0.4 rule)",
                                      "V1-45", "V2", "VG"])  # fmt: skip
    ax.invert_yaxis()
    ax.set_xlim(0.15, 0.9)
    ax.set_xlabel("Detection balanced accuracy, unseen bearings (S1 95 % interval)")
    ax.set_title("Detection at 900 rpm by arm")
    _caption(fig, "V2, V1-45 and VG are secondary and descriptive.")
    paths.append(figdir / "fig1_ba_by_arm.png")
    fig.savefig(paths[-1])
    plt.close(fig)

    # 2. S2 replicate distribution of ΔBA.
    rep = pd.read_csv(g6 / "s2_replicates.csv")["delta_ba"].to_numpy()
    lo, hi = r["primary"]["S2"]["ci95"]
    d = r["primary"]["S2"]["delta_ba"]
    fig, ax = plt.subplots(figsize=(5.2, 2.8))
    ax.hist(rep, bins=60, color=BLUE, edgecolor="white", linewidth=0.5)
    top = ax.get_ylim()[1]
    ax.set_ylim(0, top * 1.25)
    box = {"facecolor": "white", "edgecolor": "none", "pad": 1}
    for x, lbl, ha in [(lo, f"2.5 % {lo:+.3f} ", "right"), (hi, f" 97.5 % {hi:+.3f}", "left")]:
        ax.axvline(x, color=INK2, lw=1, ls="--")
        ax.text(x, top * 1.12, lbl, fontsize=7, color=INK2, ha=ha, bbox=box)
    ax.axvline(0, color=INK, lw=1)
    ax.axvline(d, color=ORANGE, lw=2)
    ax.text(d, top * 1.12, f"observed {d:+.3f}", fontsize=8, color=INK, ha="center", bbox=box)
    ax.set_xlabel("ΔBA = BA(V1) − BA(C0), 10 000 class-stratified paired bearing draws")
    ax.set_ylabel("replicates")
    ax.set_title("S2 paired bootstrap of ΔBA (P3 needs the 2.5 % bound > 0)")
    _caption(fig)
    paths.append(figdir / "fig2_s2_delta_ba.png")
    fig.savefig(paths[-1])
    plt.close(fig)

    # 3. Permutation null.
    null = pd.read_csv(g6 / "permutation_null.csv")["ba"].to_numpy()
    obs = r["primary"]["S3"]["observed_ba"]
    fig, ax = plt.subplots(figsize=(5.2, 2.8))
    ax.hist(null, bins=60, color=GREY, edgecolor="white", linewidth=0.5)
    ax.axvline(obs, color=BLUE, lw=2)
    s3 = r["primary"]["S3"]
    label = f" V1 observed {obs:.3f}\n p = {s3['p']:.4f} (k = {s3['k']})"
    ax.text(obs, ax.get_ylim()[1] * 0.85, label, fontsize=8, color=INK)
    ax.axvline(np.quantile(null, 0.95), color=INK2, lw=1, ls="--")
    ax.text(np.quantile(null, 0.95), ax.get_ylim()[1] * 0.4, " 95th pct", fontsize=7, color=INK2)
    ax.set_xlabel("Pooled outer BA of the full nested V1 procedure under permuted bearing labels")
    ax.set_ylabel("permutations")
    ax.set_title("S3 empirical null, 9 999 permutations (P2 needs p ≤ 0.05)")
    _caption(fig)
    paths.append(figdir / "fig3_permutation_null.png")
    fig.savefig(paths[-1])
    plt.close(fig)

    # 4. Selected bands per fold and arm.
    sb = pd.read_csv(g6 / "selected_bands.csv")
    arms4 = ["V1", "V1-45", "V2", "VG", "C0"]
    fig, ax = plt.subplots(figsize=(5.6, 3.4))
    ax.axvspan(6.4, 25.6, color=ORANGE, alpha=0.10, lw=0)
    ax.text(20.8, -0.9, "D0 6.4–25.6 kHz", ha="center", fontsize=7, color=INK2)
    ax.axvline(16, color=INK2, lw=1, ls=":")
    ax.text(16.2, len(arms4) * 6 - 0.6, "16 kHz inverter", fontsize=7, color=INK2)
    y = 0
    ticks, labels = [], []
    for arm in arms4:
        for _, row in sb[sb.arm == arm].iterrows():
            ax.plot([row.f_lo_hz / 1e3, row.f_hi_hz / 1e3], [y, y], lw=4,
                    color=ARM_COLOR[arm], solid_capstyle="round")  # fmt: skip
            ticks.append(y)
            labels.append(f"{arm} f{int(row.fold)}")
            y += 1
        y += 1
    ax.set_yticks(ticks, labels, fontsize=6)
    ax.invert_yaxis()
    ax.set_xlim(0, 28)
    ax.set_xlabel("Demodulation band (kHz)")
    ax.set_title("Band selected per outer fold")
    _caption(fig)
    paths.append(figdir / "fig4_selected_bands.png")
    fig.savefig(paths[-1])
    plt.close(fig)

    # 5. Per-bearing accuracy, V1 vs C0.
    pb = pd.DataFrame(ph["per_bearing_accuracy_900rpm"])
    order = {"healthy": 0, "outer": 1, "inner": 2}
    pb = pb.sort_values(
        ["label", "bearing"], key=lambda s: s.map(order) if s.name == "label" else s
    )
    fig, ax = plt.subplots(figsize=(6.0, 2.9))
    x = np.arange(len(pb))
    ax.bar(x - 0.2, pb["V1"], width=0.38, color=BLUE, label="V1")
    ax.bar(x + 0.2, pb["C0"], width=0.38, color=ORANGE, label="C0")
    names = [b + ("*" if b in ("KI04", "KI14") else "") for b in pb["bearing"]]
    ax.set_xticks(x, names, rotation=60, fontsize=7)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("segment accuracy (detection)")
    for b in (5, 10):
        ax.axvline(b - 0.5, color=INK2, lw=0.8)
    for xc, txt in [(2, "healthy"), (7, "outer race"), (12, "inner race")]:
        ax.text(xc, 1.07, txt, ha="center", fontsize=7, color=INK2)
    ax.legend(frameon=False, fontsize=7, loc="center right")
    ax.set_title("Per-bearing detection accuracy at 900 rpm, outer-test predictions", pad=14)
    _caption(fig, "* multiple damage (KI04, KI14; decision D-23). No bar = 0.", y=-0.16)
    paths.append(figdir / "fig5_per_bearing.png")
    fig.savefig(paths[-1])
    plt.close(fig)

    # 6. Confusion matrices.
    from matplotlib.colors import LinearSegmentedColormap

    cmap = LinearSegmentedColormap.from_list("seq", SEQ)
    arms6 = ["V1", "C0", "R0", "VG"]
    fig, axes = plt.subplots(1, 4, figsize=(7.2, 2.2))
    for ax, arm in zip(axes, arms6, strict=True):
        cm = np.array(au["arms"][arm]["confusion_healthy_damaged"])
        ax.imshow(cm / cm.sum(axis=1, keepdims=True), cmap=cmap, vmin=0, vmax=1)
        for i in range(2):
            for j in range(2):
                frac = cm[i, j] / cm[i].sum()
                ax.text(j, i, f"{cm[i, j]}\n{frac:.0%}", ha="center", va="center", fontsize=7,
                        color="white" if frac > 0.55 else INK)  # fmt: skip
        ax.set_xticks([0, 1], ["healthy", "damaged"], fontsize=7)
        ax.set_yticks([0, 1], ["healthy", "damaged"] if arm == arms6[0] else ["", ""], fontsize=7)
        ax.set_xlabel("predicted", fontsize=7)
        ax.grid(False)
        ax.set_title(f"{arm}  BA {au['arms'][arm]['ba']:.3f}", fontsize=8)
    axes[0].set_ylabel("true", fontsize=7)
    fig.suptitle("Detection confusion matrices at 900 rpm (row-normalised shading)", fontsize=9)
    _caption(fig)
    paths.append(figdir / "fig6_confusion.png")
    fig.savefig(paths[-1])
    plt.close(fig)

    # 7. Inner-CV score by band, V1, one line per fold (selection landscape).
    ins = pd.read_csv(g6 / "inner_scores.csv")
    fig, ax = plt.subplots(figsize=(5.6, 2.9))
    shades = ["#9dc8f7", "#6aabf1", "#338ced", "#1b64be", "#0e3d7e"]
    for k in range(5):
        g = ins[(ins.arm == "V1") & (ins.fold == k)].copy()
        g["centre"] = (g.f_lo_hz + g.f_hi_hz) / 2e3
        g2 = g[(g.f_hi_hz - g.f_lo_hz) == 2000].sort_values("centre")
        xs, ys = g2.centre.to_numpy(), g2.S.to_numpy(dtype=float)
        gap = np.flatnonzero(np.diff(xs) > 1.5) + 1  # break the line at excluded bands
        xs, ys = np.insert(xs, gap, np.nan), np.insert(ys, gap, np.nan)
        ax.plot(xs, ys, color=shades[k], lw=1.5, label=f"fold {k}")
        d0 = g[(g.f_lo_hz == D0[0]) & (g.f_hi_hz == D0[1])]
        ax.scatter([16.0], d0.S, color=ORANGE, s=18, zorder=3)
    ax.axhline(0.5, color=INK2, lw=0.8, ls="--")
    ax.set_xlabel("Band centre (kHz), 2 kHz-wide eligible bands; orange dots: D0 (centre 16 kHz)")
    ax.set_ylabel("inner-CV BA (training bearings)")
    ax.set_title("V1 inner selection score by band and outer fold")
    ax.legend(frameon=False, fontsize=6, ncol=5, loc="lower center")
    _caption(fig)
    paths.append(figdir / "fig7_inner_scores.png")
    fig.savefig(paths[-1])
    plt.close(fig)

    # 8. Per-condition BA (RQ4 descriptive): v0.4 rule (R0) vs VG.
    pc = ph["per_condition_ba"]
    fig, ax = plt.subplots(figsize=(5.2, 2.8))
    x = np.arange(len(CONDITIONS))
    ax.bar(x - 0.2, [pc["R0_envelope_rule_v04"][c] for c in CONDITIONS], 0.38, color=GREY,
           label="R0 (v0.4 envelope rule, D0)")  # fmt: skip
    ax.bar(x + 0.2, [pc["VG"][c] for c in CONDITIONS], 0.38, color=AQUA,
           label="VG (band selected on all conditions)")  # fmt: skip
    ax.axhline(0.5, color=INK2, lw=0.8, ls="--")
    ax.set_xticks(x, ["900 rpm\nM07 F10", "1500 rpm\nM01 F10", "1500 rpm\nM07 F04",
                      "1500 rpm\nM07 F10"], fontsize=7)  # fmt: skip
    ax.set_ylim(0, 1)
    ax.set_ylabel("detection BA (point value)")
    ax.legend(frameon=False, fontsize=7, loc="upper left")
    ax.set_title("Detection by operating condition (secondary RQ4, descriptive)")
    _caption(fig, "Point values without intervals, as in v0.4.")
    paths.append(figdir / "fig8_conditions.png")
    fig.savefig(paths[-1])
    plt.close(fig)
    return paths


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--g6", type=Path, default=RESULTS / "G6")
    ap.add_argument("--out", type=Path, default=RESULTS)
    args = ap.parse_args(argv)
    au, ph = audit(args.g6), posthoc(args.g6)
    paths = figures(args.g6, args.out / "figures", ph, au)
    (args.out / "g6_audit_posthoc.json").write_text(
        json.dumps({"audit": au, "posthoc": ph}, indent=2, default=str) + "\n", encoding="utf-8"
    )
    print(json.dumps(au, indent=1, default=str))
    for p in paths:
        print("wrote", p.relative_to(REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
