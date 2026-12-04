#!/usr/bin/env python3
"""Reproducible statistical & visual analysis of Gemma 4 Developer Agent submissions.

Reads data/submissions_summary.csv and data/leaderboard_distribution.json,
verifies the N=58 truncated scoring lattice on both public and private splits,
computes byte-identical replicate statistics and exact permutation tests,
evaluates retrospective 2-submission selection portfolios, and generates charts.
"""

from __future__ import annotations

import csv
import itertools
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "data" / "submissions_summary.csv"
LB_PATH = ROOT / "data" / "leaderboard_distribution.json"
FIG_DIR = ROOT / "figures"
OUT_JSON = ROOT / "data" / "analysis_results.json"


def check_lattice(scores: list[float], n_min: int = 50, n_max: int = 75) -> dict[str, list[int]]:
    trunc_matches, round_matches = [], []
    for n in range(n_min, n_max + 1):
        if all(any(abs(math.floor(100 * k / n + 1e-9) / 100 - s) < 1e-9 for k in range(n + 1)) for s in scores):
            trunc_matches.append(n)
        if all(any(abs(round(k / n, 2) - s) < 1e-9 for k in range(n + 1)) for s in scores):
            round_matches.append(n)
    return {"truncated": trunc_matches, "rounded": round_matches}


def pearson_r(xs: list[float], ys: list[float]) -> float:
    mx, my = statistics.mean(xs), statistics.mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return num / den if den else 0.0


def rankdata(vals: list[float]) -> list[float]:
    indexed = sorted(enumerate(vals), key=lambda x: x[1])
    ranks = [0.0] * len(vals)
    i = 0
    while i < len(indexed):
        j = i + 1
        while j < len(indexed) and indexed[j][1] == indexed[i][1]:
            j += 1
        avg_rank = 0.5 * (i + j - 1) + 1.0
        for k in range(i, j):
            ranks[indexed[k][0]] = avg_rank
        i = j
    return ranks


def spearman_rho(xs: list[float], ys: list[float]) -> float:
    return pearson_r(rankdata(xs), rankdata(ys))


def exact_permutation_test(a: list[float], b: list[float]) -> dict[str, float]:
    """Exact two-sided and one-sided (mean(a) > mean(b)) permutation test."""
    pooled = a + b
    na = len(a)
    obs_diff = statistics.mean(a) - statistics.mean(b)
    total = 0
    ge_one_sided = 0
    ge_two_sided = 0
    for idxs in itertools.combinations(range(len(pooled)), na):
        idx_set = set(idxs)
        ga = [pooled[i] for i in idxs]
        gb = [pooled[i] for i in range(len(pooled)) if i not in idx_set]
        diff = statistics.mean(ga) - statistics.mean(gb)
        total += 1
        if diff >= obs_diff - 1e-12:
            ge_one_sided += 1
        if abs(diff) >= abs(obs_diff) - 1e-12:
            ge_two_sided += 1
    return {
        "n_a": na,
        "n_b": len(b),
        "mean_a": round(statistics.mean(a), 6),
        "mean_b": round(statistics.mean(b), 6),
        "obs_diff": round(obs_diff, 6),
        "n_permutations": total,
        "p_one_sided": round(ge_one_sided / total, 6),
        "p_two_sided": round(ge_two_sided / total, 6),
    }


def pooled_within_sd(groups_scores: list[list[float]]) -> tuple[float, int]:
    ss, df = 0.0, 0
    for vals in groups_scores:
        if len(vals) > 1:
            m = statistics.mean(vals)
            ss += sum((v - m) ** 2 for v in vals)
            df += len(vals) - 1
    return (math.sqrt(ss / df) if df > 0 else 0.0), df


def load_rows() -> list[dict]:
    with CSV_PATH.open() as f:
        return list(csv.DictReader(f))


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    rows = load_rows()
    lb = json.loads(LB_PATH.read_text())

    # Valid normal-bytes runs (exclude ERROR/dropped, 3KB faulty GPU, and broken 0.01 arm-hh-rr)
    valid = []
    for r in rows:
        if r["status"] != "COMPLETE" or not r["public_score"] or not r["private_score"]:
            continue
        tb = int(r["total_bytes"]) if r["total_bytes"] else 0
        pub = float(r["public_score"])
        priv = float(r["private_score"])
        if tb > 10000 and pub >= 0.05:
            valid.append({
                "id": int(r["submission_id"]),
                "date": r["submitted_date_utc"],
                "group": r["config_group"],
                "arm": r["arm"],
                "pub": pub,
                "priv": priv,
                "pub_k": int(r["public_k_of_58"]),
                "priv_k": int(r["private_k_of_58"]),
                "bytes": tb,
                "selected": r["is_selected"] == "true",
                "family": r["family"],
            })

    # 1. Lattice verification
    pub_all_lb = [float(k) for k in lb["public_leaderboard_histogram"].keys()]
    priv_all_lb = [float(k) for k in lb["private_leaderboard_histogram"].keys()]
    sub_pub = sorted({v["pub"] for v in valid})
    sub_priv = sorted({v["priv"] for v in valid})
    lattice_check = {
        "our_public_scores": check_lattice(sub_pub),
        "our_private_scores": check_lattice(sub_priv),
        "all_public_lb_scores": check_lattice(pub_all_lb),
        "all_private_lb_scores": check_lattice(priv_all_lb),
    }

    # 2. Overall correlation & shift (N=45 valid runs)
    pubs = [v["pub"] for v in valid]
    privs = [v["priv"] for v in valid]
    pub_ks = [v["pub_k"] / 58.0 for v in valid]
    priv_ks = [v["priv_k"] / 58.0 for v in valid]
    overall = {
        "n_valid": len(valid),
        "pub_mean": round(statistics.mean(pubs), 4),
        "pub_sd": round(statistics.stdev(pubs), 4),
        "priv_mean": round(statistics.mean(privs), 4),
        "priv_sd": round(statistics.stdev(privs), 4),
        "mean_shift_priv_minus_pub": round(statistics.mean(privs) - statistics.mean(pubs), 4),
        "pearson_r_disp": round(pearson_r(pubs, privs), 4),
        "spearman_rho_disp": round(spearman_rho(pubs, privs), 4),
        "pearson_r_exact_k": round(pearson_r(pub_ks, priv_ks), 4),
    }

    # 3. Byte-identical replicate groups (n >= 2)
    by_group: dict[str, list[dict]] = defaultdict(list)
    for v in valid:
        by_group[v["group"]].append(v)

    rep_groups = []
    for g, items in sorted(by_group.items(), key=lambda kv: (-len(kv[1]), -statistics.mean(x["priv"] for x in kv[1]))):
        if len(items) < 2:
            continue
        gp = [x["pub"] for x in items]
        gq = [x["priv"] for x in items]
        gpk = [x["pub_k"] / 58.0 for x in items]
        gqk = [x["priv_k"] / 58.0 for x in items]
        diffs = [q - p for p, q in zip(gp, gq)]
        rep_groups.append({
            "config_group": g,
            "n": len(items),
            "pub_scores": gp,
            "priv_scores": gq,
            "pub_k": [x["pub_k"] for x in items],
            "priv_k": [x["priv_k"] for x in items],
            "pub_mean": round(statistics.mean(gp), 4),
            "pub_sd": round(statistics.stdev(gp), 4),
            "priv_mean": round(statistics.mean(gq), 4),
            "priv_sd": round(statistics.stdev(gq), 4),
            "pub_mean_exact": round(statistics.mean(gpk), 4),
            "priv_mean_exact": round(statistics.mean(gqk), 4),
            "shift_mean": round(statistics.mean(diffs), 4),
        })

    n_replicates_total = sum(g["n"] for g in rep_groups)
    sw_pub_disp, df_pub = pooled_within_sd([g["pub_scores"] for g in rep_groups])
    sw_priv_disp, df_priv = pooled_within_sd([g["priv_scores"] for g in rep_groups])
    sw_pub_exact, _ = pooled_within_sd([[k / 58.0 for k in g["pub_k"]] for g in rep_groups])
    sw_priv_exact, _ = pooled_within_sd([[k / 58.0 for k in g["priv_k"]] for g in rep_groups])

    # Within-config centered correlation (regression to mean check)
    centered_pub, centered_priv = [], []
    for g in rep_groups:
        mp, mq = statistics.mean(g["pub_scores"]), statistics.mean(g["priv_scores"])
        for p, q in zip(g["pub_scores"], g["priv_scores"]):
            centered_pub.append(p - mp)
            centered_priv.append(q - mq)

    # 4. Exact permutation tests for harness overfitting (tau_split)
    hh_priv = [x["priv"] for x in by_group["arm-hh"]]
    tp_priv = [x["priv"] for x in by_group["arm-hh-tp"]]
    skill_priv = [x["priv"] for x in by_group["arm-hhc-skill"]]
    rc_priv = [x["priv"] for x in by_group["arm-hh-rc"]]
    hh_shift = [x["priv"] - x["pub"] for x in by_group["arm-hh"]]
    tp_shift = [x["priv"] - x["pub"] for x in by_group["arm-hh-tp"]]
    skill_shift = [x["priv"] - x["pub"] for x in by_group["arm-hhc-skill"]]

    # Pool of skill-tool augmented hh variants (hhc-skill + hh-tp + hh-rc)
    augmented_priv = skill_priv + tp_priv + rc_priv
    augmented_shift = skill_shift + tp_shift + [x["priv"] - x["pub"] for x in by_group["arm-hh-rc"]]

    perm_tests = {
        "arm_hh_vs_arm_hh_tp_private": exact_permutation_test(hh_priv, tp_priv),
        "arm_hh_vs_arm_hh_tp_shift": exact_permutation_test(hh_shift, tp_shift),
        "arm_hh_vs_arm_hhc_skill_private": exact_permutation_test(hh_priv, skill_priv),
        "arm_hh_vs_all_augmented_private": exact_permutation_test(hh_priv, augmented_priv),
        "arm_hh_vs_all_augmented_shift": exact_permutation_test(hh_shift, augmented_shift),
    }

    # 5. Retrospective 2-submission portfolio evaluation
    by_id = {v["id"]: v for v in valid}
    pair_eval = []
    for label, id1, id2 in [
        ("Actual selected: 2x arm-hhc-skill (57613013 + 57646439)", 57613013, 57646439),
        ("Diversified: hhc-skill + arm-hh (57613013 + 57139793)", 57613013, 57139793),
        ("Diversified: hhc-skill + arm-cave (57613013 + 57414171)", 57613013, 57414171),
        ("Diversified: hhc-skill + arm-hh-t0 (57613013 + 58073595)", 57613013, 58073595),
        ("Diversified: hhc-skill + arm-hh-tp (57613013 + 57849515)", 57613013, 57849515),
        ("Oracle public top-2: 57613013 + 57646439", 57613013, 57646439),
    ]:
        a, b = by_id[id1], by_id[id2]
        pair_eval.append({
            "label": label,
            "ids": [id1, id2],
            "public_best": max(a["pub"], b["pub"]),
            "private_best": max(a["priv"], b["priv"]),
            "priv_scores": [a["priv"], b["priv"]],
        })

    all_pairs_best = [max(a["priv"], b["priv"]) for a, b in itertools.combinations(valid, 2)]
    all_pairs_ge_017 = sum(1 for x in all_pairs_best if x >= 0.17) / len(all_pairs_best)

    results = {
        "lattice_check": lattice_check,
        "overall_valid_runs": overall,
        "replicate_summary": {
            "n_groups": len(rep_groups),
            "n_replicates_total": n_replicates_total,
            "pooled_within_sd_pub_disp": round(sw_pub_disp, 4),
            "pooled_within_sd_priv_disp": round(sw_priv_disp, 4),
            "pooled_within_sd_pub_exact": round(sw_pub_exact, 4),
            "pooled_within_sd_priv_exact": round(sw_priv_exact, 4),
            "df": df_pub,
            "within_config_pub_priv_r": round(pearson_r(centered_pub, centered_priv), 4),
        },
        "replicate_groups": rep_groups,
        "permutation_tests": perm_tests,
        "retrospective_pairs": pair_eval,
        "all_valid_pairs_count": len(all_pairs_best),
        "all_valid_pairs_frac_ge_017": round(all_pairs_ge_017, 4),
    }

    OUT_JSON.write_text(json.dumps(results, indent=2) + "\n")

    # Print readable summary
    print("=== LATTICE CHECK ===")
    print(json.dumps(lattice_check, indent=2))
    print("=== OVERALL VALID RUNS (N=%d) ===" % len(valid))
    print(json.dumps(overall, indent=2))
    print("=== REPLICATE GROUPS (%d runs across %d configs) ===" % (n_replicates_total, len(rep_groups)))
    for g in rep_groups:
        print(f"  {g['config_group']:15s} n={g['n']} pub={g['pub_mean']:.3f} (sd={g['pub_sd']:.3f}) -> priv={g['priv_mean']:.3f} (sd={g['priv_sd']:.3f}) shift={g['shift_mean']:+.3f}")
    print("  Pooled within-config SD: pub=%.4f priv=%.4f (exact: pub=%.4f priv=%.4f, df=%d)" % (
        sw_pub_disp, sw_priv_disp, sw_pub_exact, sw_priv_exact, df_pub))
    print("  Within-config centered r(pub, priv):", round(pearson_r(centered_pub, centered_priv), 4))
    print("=== PERMUTATION TESTS ===")
    for k, v in perm_tests.items():
        print(f"  {k}: diff={v['obs_diff']:+.4f}, p_one={v['p_one_sided']:.4f}, p_two={v['p_two_sided']:.4f}")
    print("=== RETROSPECTIVE PAIRS ===")
    for p in pair_eval:
        print(f"  {p['label']}: pub_best={p['public_best']:.2f} -> priv_best={p['private_best']:.2f}")

    # Plot 1: Public vs Private Scatter (45 valid runs)
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#444444", "axes.linewidth": 0.8})
    fig, ax = plt.subplots(figsize=(8.2, 6.2), dpi=180)
    rng = np.random.default_rng(42)

    # Diagonal y=x and medal zones
    lims = [0.04, 0.24]
    ax.plot(lims, lims, "--", color="#888888", lw=1.1, label="y = x (no split shift)")
    ax.axhspan(0.17, 0.24, color="#d9f0d3", alpha=0.35, label="Private Bronze/Silver zone (>= 0.17)")
    ax.axhline(0.20, color="#b8860b", ls=":", lw=1.1, label="Private Gold cutoff (0.20)")

    # OLS trendline
    m_ols, b_ols = np.polyfit(pubs, privs, 1)
    xs_line = np.linspace(0.09, 0.23, 100)
    ax.plot(xs_line, m_ols * xs_line + b_ols, color="#2b5c8f", lw=1.6, alpha=0.85,
            label=f"OLS fit (r = {overall['pearson_r_disp']:+.2f}, slope = {m_ols:.2f})")

    # Group plotting categories
    for v in valid:
        jx = float(rng.uniform(-0.0022, 0.0022))
        jy = float(rng.uniform(-0.0022, 0.0022))
        x, y = v["pub"] + jx, v["priv"] + jy
        if v["selected"]:
            ax.scatter(x, y, s=110, color="#d62728", edgecolor="black", lw=1.0, zorder=5)
        elif v["group"] == "arm-hh":
            ax.scatter(x, y, s=80, color="#1f77b4", marker="s", edgecolor="white", lw=0.7, zorder=4)
        elif v["group"] == "arm-hh-tp":
            ax.scatter(x, y, s=80, color="#ff7f0e", marker="^", edgecolor="white", lw=0.7, zorder=4)
        elif v["group"] == "arm-hhc-skill":
            ax.scatter(x, y, s=70, color="#9467bd", marker="D", edgecolor="white", lw=0.7, zorder=3)
        else:
            ax.scatter(x, y, s=50, color="#7f7f7f", alpha=0.65, edgecolor="white", lw=0.5, zorder=2)

    # Legend proxies (computed counts)
    n_sel = sum(1 for v in valid if v["selected"])
    n_hh = sum(1 for v in valid if not v["selected"] and v["group"] == "arm-hh")
    n_skill = sum(1 for v in valid if not v["selected"] and v["group"] == "arm-hhc-skill")
    n_tp = sum(1 for v in valid if not v["selected"] and v["group"] == "arm-hh-tp")
    n_other = len(valid) - n_sel - n_hh - n_skill - n_tp
    ax.scatter([], [], s=110, color="#d62728", edgecolor="black", label=f"Selected 2/2 (hhc-skill r1, r2; n={n_sel})")
    ax.scatter([], [], s=80, color="#1f77b4", marker="s", label=f"arm-hh baseline (n={n_hh})")
    ax.scatter([], [], s=70, color="#9467bd", marker="D", label=f"arm-hhc-skill unselected (n={n_skill})")
    ax.scatter([], [], s=80, color="#ff7f0e", marker="^", label=f"arm-hh-tp (n={n_tp})")
    ax.scatter([], [], s=50, color="#7f7f7f", alpha=0.65, label=f"Other valid runs (n={n_other})")

    # Key annotations (placed cleanly away from legend)
    ax.annotate("57613013 (Selected)\n0.22 -> 0.13", xy=(0.22, 0.13), xytext=(0.190, 0.147),
                arrowprops=dict(arrowstyle="->", color="#d62728", lw=0.9), fontsize=8.5, color="#a51d1d", fontweight="bold")
    ax.annotate("58073595 (arm-hh-t0)\n0.18 -> 0.18", xy=(0.18, 0.18), xytext=(0.135, 0.195),
                arrowprops=dict(arrowstyle="->", color="#333333", lw=0.9), fontsize=8.5, color="#222222")
    ax.annotate("59041172 (hhc-skill r7)\n0.13 -> 0.17", xy=(0.13, 0.17), xytext=(0.065, 0.182),
                arrowprops=dict(arrowstyle="->", color="#6a3d9a", lw=0.9), fontsize=8.5, color="#6a3d9a")

    ax.set_xlim(0.05, 0.24)
    ax.set_ylim(0.04, 0.22)
    ax.set_xlabel("Public Leaderboard Score (58 tasks, truncated k/58)")
    ax.set_ylabel("Private Leaderboard Score (58 tasks, truncated k/58)")
    ax.set_title(f"Public vs. Private Score Across {len(valid)} Valid Submissions (Pearson r = {overall['pearson_r_disp']:+.3f})")
    ax.grid(True, ls=":", alpha=0.4)
    ax.legend(loc="lower right", fontsize=8, framealpha=0.92)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "public_vs_private_scatter.png")
    plt.close(fig)

    # Plot 2: Byte-Identical Replicate Config Comparison
    ordered = sorted(rep_groups, key=lambda g: g["priv_mean"], reverse=True)
    labels = [f"{g['config_group']}\n(n={g['n']})" for g in ordered]
    y_pos = np.arange(len(ordered))
    pub_means = [g["pub_mean"] for g in ordered]
    priv_means = [g["priv_mean"] for g in ordered]

    fig, ax = plt.subplots(figsize=(8.6, 5.4), dpi=180)
    h = 0.34
    ax.barh(y_pos - h / 2, pub_means, height=h, color="#6baed6", edgecolor="#2171b5", label="Public Mean (k/58)")
    ax.barh(y_pos + h / 2, priv_means, height=h, color="#fd8d3c", edgecolor="#d94701", label="Private Mean (k/58)")

    # Overlay individual replicate dots
    for idx, g in enumerate(ordered):
        ax.scatter(g["pub_scores"], [idx - h / 2] * g["n"], color="#08306b", s=22, zorder=4)
        ax.scatter(g["priv_scores"], [idx + h / 2] * g["n"], color="#7f2704", s=22, zorder=4)
        ax.text(max(g["pub_mean"], g["priv_mean"], max(g["pub_scores"]), max(g["priv_scores"])) + 0.004,
                idx, f"Δ={g['shift_mean']:+.3f}", va="center", fontsize=8.5,
                color="#b2182b" if g["shift_mean"] <= -0.03 else "#222222",
                fontweight="bold" if g["config_group"] in ("arm-hh", "arm-hh-tp", "arm-hhc-skill") else "normal")

    ax.axvline(0.17, color="#2ca02c", ls="--", lw=1.0, alpha=0.7, label="Private Bronze/Silver threshold (0.17)")
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlim(0.06, 0.255)
    ax.set_xlabel("Score (individual dots = byte-identical replicates)")
    ax.set_title("Byte-Identical Replicate Groups (29 Runs Across 9 Configs): Public vs. Private", pad=16)
    ax.text(0.5, 1.01, "arm-hh (0.160) vs. arm-hh-tp (0.120): permutation p = 0.0079 | vs. 15 augmented runs: p = 0.0049",
            transform=ax.transAxes, ha="center", va="bottom", fontsize=8.5, color="#555555")
    ax.grid(True, axis="x", ls=":", alpha=0.4)
    ax.legend(loc="lower right", fontsize=8.5, framealpha=0.92)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "replicate_config_shift.png")
    plt.close(fig)

    # Plot 3: Two-panel figure (arm-hhc-skill 7 chronological runs + 1,035 pairs portfolio outcome)
    hhc_runs = sorted([v for v in valid if v["group"] == "arm-hhc-skill"], key=lambda x: x["id"])
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.6), dpi=180)

    # Left panel: 7 chronological pulls of arm-hhc-skill
    run_labels = [f"#{i+1}\n{r['date'][5:10]}" for i, r in enumerate(hhc_runs)]
    x_idx = np.arange(len(hhc_runs))
    w = 0.36
    ax1.bar(x_idx - w / 2, [r["pub"] for r in hhc_runs], width=w, color="#6baed6", edgecolor="#2171b5", label="Public Score")
    ax1.bar(x_idx + w / 2, [r["priv"] for r in hhc_runs], width=w, color="#fd8d3c", edgecolor="#d94701", label="Private Score")
    for i, r in enumerate(hhc_runs):
        if r["selected"]:
            ax1.text(i - w / 2, r["pub"] + 0.005, f"{r['pub']:.2f}*", ha="center", va="bottom", fontsize=8, fontweight="bold", color="#a51d1d")
        else:
            ax1.text(i - w / 2, r["pub"] + 0.005, f"{r['pub']:.2f}", ha="center", va="bottom", fontsize=7.5, color="#08306b")
        ax1.text(i + w / 2, r["priv"] + 0.005, f"{r['priv']:.2f}", ha="center", va="bottom", fontsize=7.5,
                 fontweight="bold" if r["priv"] >= 0.17 else "normal",
                 color="#1b7837" if r["priv"] >= 0.17 else "#7f2704")
    ax1.axhline(0.17, color="#2ca02c", ls="--", lw=1.0, alpha=0.75, label="Private Silver/Bronze (0.17)")
    ax1.set_xticks(x_idx)
    ax1.set_xticklabels(run_labels, fontsize=8.5)
    ax1.set_ylim(0.0, 0.255)
    ax1.set_ylabel("Score (k/58 truncated)")
    ax1.set_title("arm-hhc-skill: 7 Identical-ZIP Runs (* = selected)")
    ax1.grid(True, axis="y", ls=":", alpha=0.4)
    ax1.legend(loc="upper right", fontsize=7.8, framealpha=0.92)

    # Right panel: Distribution of best-of-2 Private scores across all 1,035 valid pairs
    pair_counts = Counter(round(x, 2) for x in all_pairs_best)
    scores_sorted = sorted(pair_counts.keys())
    pcts = [100.0 * pair_counts[s] / len(all_pairs_best) for s in scores_sorted]
    bar_colors = ["#2ca02c" if s >= 0.17 else "#bdbdbd" for s in scores_sorted]
    ax2.bar([str(f"{s:.2f}") for s in scores_sorted], pcts, color=bar_colors, edgecolor="#444444", linewidth=0.7)
    for idx_s, (s, pct) in enumerate(zip(scores_sorted, pcts)):
        ax2.text(idx_s, pct + 0.9, f"{pct:.1f}%", ha="center", va="bottom", fontsize=8)
    # Highlight Actual selected vs Diversified strategies
    idx_013 = scores_sorted.index(0.13)
    idx_017 = scores_sorted.index(0.17)
    idx_018 = scores_sorted.index(0.18)
    ax2.annotate("Actual selected\n(2x hhc-skill: 0.13)", xy=(idx_013, pcts[idx_013] + 3.8), xytext=(idx_013 - 0.1, pcts[idx_013] + 11.5),
                 ha="center", fontsize=8, color="#a51d1d", fontweight="bold",
                 arrowprops=dict(arrowstyle="->", color="#a51d1d", lw=0.9))
    ax2.annotate("hhc-skill + arm-hh\n(or + arm-cave): 0.17", xy=(idx_017, pcts[idx_017] + 3.8), xytext=(idx_017 - 0.35, pcts[idx_017] + 12.5),
                 ha="center", fontsize=8, color="#1b7837", fontweight="bold",
                 arrowprops=dict(arrowstyle="->", color="#1b7837", lw=0.9))
    ax2.annotate("hhc-skill +\narm-hh-t0: 0.18", xy=(idx_018, pcts[idx_018] + 3.8), xytext=(idx_018 + 0.05, pcts[idx_018] + 15.0),
                 ha="center", fontsize=8, color="#1b7837",
                 arrowprops=dict(arrowstyle="->", color="#1b7837", lw=0.9))
    ax2.set_ylim(0, max(pcts) + 18)
    ax2.set_xlabel("Best-of-2 Private Score")
    ax2.set_ylabel("Share of 1,035 Possible Pairs (%)")
    ax2.set_title(f"All 1,035 Valid 2-Slot Pairs ({100*all_pairs_ge_017:.1f}% >= 0.17)")
    ax2.grid(True, axis="y", ls=":", alpha=0.4)

    fig.tight_layout(w_pad=2.5)
    fig.savefig(FIG_DIR / "portfolio_and_hhc_runs.png")
    plt.close(fig)

    # Plot 4: Minimalist Engineering Workflow & Resource Guardrails Diagram
    fig, ax = plt.subplots(figsize=(10.5, 4.0), dpi=180)
    ax.set_xlim(0, 10.5)
    ax.set_ylim(0, 4.0)
    ax.axis("off")

    ax.text(5.25, 3.68, "AI-Assisted Workflow, Operational Guardrails & Compute Sources",
            ha="center", va="center", fontsize=12, fontweight="bold", color="#1a1a1a")

    def draw_box(x, y, w, h, title, body, fc="#f5f7fa", ec="#4a6fa5"):
        box = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.08,rounding_size=0.12",
                             facecolor=fc, edgecolor=ec, linewidth=1.3)
        ax.add_patch(box)
        ax.text(x + w / 2, y + h * 0.66, title, ha="center", va="center", fontsize=9.2, fontweight="bold", color="#111111")
        ax.text(x + w / 2, y + h * 0.30, body, ha="center", va="center", fontsize=8.0, color="#333333")

    def draw_arrow(x1, y1, x2, y2, bidirectional=False):
        style = "<->" if bidirectional else "->"
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle=style, color="#555555", lw=1.3, shrinkA=2, shrinkB=2))

    # Row 1: Builder <-> Reviewer -> Guardrails -> Kaggle Cluster -> Verification -> VOI Loop
    draw_box(0.35, 2.15, 2.15, 1.05, "Builder Agent", "Claude / Codex / Gemini\n(consumer subscriptions)", fc="#eef4fc", ec="#2b5c8f")
    draw_box(0.35, 0.85, 2.15, 0.90, "Adversarial Reviewer", "Separate model family\n(caught VOI & prior bugs)", fc="#eef4fc", ec="#2b5c8f")
    draw_arrow(1.425, 1.83, 1.425, 2.07, bidirectional=True)

    draw_box(3.05, 2.15, 2.15, 1.05, "Submit Guardrails", "Dry-run preflight + attempt.json\nLIVE flag switch for autopilot", fc="#fff7ec", ec="#d95f02")
    draw_arrow(2.58, 2.675, 2.97, 2.675)

    draw_box(5.75, 2.15, 2.05, 1.05, "Kaggle Cluster", "52 scored submissions\n(31B on 4xL4, official scorer)", fc="#f3f0f8", ec="#6a3d9a")
    draw_arrow(5.28, 2.675, 5.67, 2.675)

    draw_box(8.35, 2.15, 1.85, 1.05, "Readback Checks", "SDK total_bytes (3,230 B)\nBrowser DOM 2/2 verify", fc="#edf8e9", ec="#2ca02c")
    draw_arrow(7.88, 2.675, 8.27, 2.675)

    draw_box(5.75, 0.85, 4.45, 0.90, "Forum Delta Watch & Bayesian VOI Loop",
             "gemma_forum_watch.py (untrusted data) + gemma_posterior.py", fc="#f7f7f7", ec="#666666")
    draw_arrow(9.27, 2.07, 9.27, 1.83)
    draw_arrow(5.67, 1.30, 4.12, 2.07)

    # Bottom footer bar: Compute footprint
    footer = FancyBboxPatch((0.35, 0.15), 9.85, 0.45, boxstyle="round,pad=0.05,rounding_size=0.08",
                            facecolor="#f0f4f0", edgecolor="#88a888", linewidth=1.0)
    ax.add_patch(footer)
    ax.text(5.275, 0.375,
            "Compute Footprint: Zero purchased GPU clusters  |  Kaggle free weekly GPU (Oct only) + Free trial / Colab + Local Apple Silicon laptop",
            ha="center", va="center", fontsize=8.3, color="#1f3b1f", fontweight="bold")

    fig.tight_layout()
    fig.savefig(FIG_DIR / "workflow_guardrails.png")
    plt.close(fig)
    print("Saved figures to", FIG_DIR)


if __name__ == "__main__":
    main()
