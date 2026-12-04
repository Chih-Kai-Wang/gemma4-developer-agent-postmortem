#!/usr/bin/env python3
"""Bayesian shrinkage posterior + Value of Information (VOI) for noisy binary-split agent benchmarks.

Standalone open-source version reading data/submissions_summary.csv.
Models byte-identical replicate readings as i.i.d. N(mu, s_w^2) with prior mu ~ N(m0, s0^2),
maps displayed 2-decimal truncated scores back to k/58, and evaluates P(best of 2 >= threshold)
both for homogeneous (same-config) and heterogeneous (mixed) 2-submission portfolios.

Usage: python3 scripts/gemma_posterior.py [--csv data/submissions_summary.csv] [--s0 0.011] [--tau 0.0]
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

M0, S0 = 0.17, 0.02
TAU = 0.0
N_TASKS = 58
THRESH = {"k>=13 (0.22)": 12.5 / N_TASKS, "k>=14 (0.24)": 13.5 / N_TASKS}


def to_k(disp: float) -> float:
    for k in range(N_TASKS + 1):
        if abs(math.floor(100 * k / N_TASKS + 1e-9) / 100 - disp) < 1e-9:
            return k / N_TASKS
    raise ValueError(f"score {disp} not on the k/{N_TASKS} truncated lattice")


def phi(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def pooled_within_sd(groups: dict) -> tuple[float, int]:
    ss, df = 0.0, 0
    for g in groups.values():
        r = g["readings"]
        if len(r) > 1:
            m = sum(r) / len(r)
            ss += sum((x - m) ** 2 for x in r)
            df += len(r) - 1
    return (math.sqrt(ss / df) if df and ss > 0 else 0.024), df


def posterior(readings: list[float], sw: float) -> tuple[float, float]:
    prec = 1.0 / S0 ** 2 + len(readings) / sw ** 2
    mean = (M0 / S0 ** 2 + sum(readings) / sw ** 2) / prec
    return mean, math.sqrt(1.0 / prec + TAU ** 2)


def p_pair(mean: float, sd: float, sw: float, t: float, k: int = 2, grid: int = 401) -> float:
    tot = 0.0
    for i in range(grid):
        z = -6.0 + 12.0 * i / (grid - 1)
        w = math.exp(-z * z / 2.0) / math.sqrt(2.0 * math.pi) * (12.0 / (grid - 1))
        mu = mean + sd * z
        p1 = 1.0 - phi((t - mu) / sw)
        tot += w * (1.0 - (1.0 - p1) ** k)
    return tot


def best_value_any_pair(groups: dict, sw: float, t: float, override=None, exclude=frozenset()) -> float:
    post = {}
    for key, g in groups.items():
        if key in exclude or (g["failed"] and not g["readings"]):
            continue
        r = g["readings"] + (override[1] if override and override[0] == key else [])
        if r:
            post[key] = (posterior(r, sw), len(r))
    best = 0.0
    keys = sorted(post)
    for i, a in enumerate(keys):
        (m, s), n = post[a]
        if n >= 2:
            best = max(best, p_pair(m, s, sw, t))
        pa = p_pair(m, s, sw, t, k=1)
        for b in keys[i + 1 :]:
            (mb, sb), _ = post[b]
            best = max(best, 1.0 - (1.0 - pa) * (1.0 - p_pair(mb, sb, sw, t, k=1)))
    return best


def voi(groups: dict, sw: float, key: str, t: float, exclude=frozenset()) -> float:
    base = best_value_any_pair(groups, sw, t, exclude=exclude)
    m, s = posterior(groups[key]["readings"], sw)
    pred_sd = math.sqrt(s ** 2 - TAU ** 2 + sw ** 2)
    tot = 0.0
    for k in range(N_TASKS + 1):
        lo = -math.inf if k == 0 else (k - 0.5) / N_TASKS
        hi = math.inf if k == N_TASKS else (k + 0.5) / N_TASKS
        w = phi((hi - m) / pred_sd) - (phi((lo - m) / pred_sd) if lo != -math.inf else 0.0)
        if w > 1e-6:
            tot += w * best_value_any_pair(groups, sw, t, override=(key, [k / N_TASKS]), exclude=exclude)
    return tot - base


def main() -> None:
    default_csv = Path(__file__).resolve().parents[1] / "data" / "submissions_summary.csv"
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(default_csv))
    ap.add_argument("--json")
    ap.add_argument("--s0", type=float, default=S0)
    ap.add_argument("--tau", type=float, default=TAU)
    ap.add_argument("--exclude-arm", action="append", default=["arm-fx"])
    a = ap.parse_args()
    globals()["S0"] = a.s0
    globals()["TAU"] = a.tau

    groups = defaultdict(lambda: {"arms": [], "ids": [], "readings": [], "failed": 0, "scored": []})
    with open(a.csv, newline="") as f:
        for row in csv.DictReader(f):
            sha = row.get("sha256_prefix", "")
            if not sha:
                continue
            g = groups[sha]
            g["arms"].append(row["arm"])
            sid = int(row["submission_id"]) if row.get("submission_id") else None
            g["ids"].append(sid)
            is_valid = (
                row.get("status") == "COMPLETE"
                and row.get("is_faulty_gpu_3kb") != "true"
                and row.get("public_score") not in ("", None)
                and float(row["public_score"]) >= 0.05
            )
            if is_valid:
                pub = float(row["public_score"])
                g["readings"].append(to_k(pub))
                g["scored"].append((row.get("submitted_date_utc") or "", sid, pub))
            elif row.get("status") in ("ERROR",) or row.get("is_faulty_gpu_3kb") == "true":
                g["failed"] += 1

    sw, df = pooled_within_sd(groups)
    exclude = frozenset(k for k, g in groups.items() if set(g["arms"]) & set(a.exclude_arm))
    rows = []
    for key, g in groups.items():
        if not g["readings"]:
            continue
        m, sd = posterior(g["readings"], sw)
        rows.append({
            "sha10": key, "arms": g["arms"], "ids": g["ids"], "readings": g["readings"],
            "failed": g["failed"], "post_mean": m, "post_sd": sd,
            "first_id": sorted(g["scored"])[0][1],
            **{f"P2 {k}": p_pair(m, sd, sw, t) for k, t in THRESH.items()},
            **{f"P1 {k}": p_pair(m, sd, sw, t, k=1) for k, t in THRESH.items()},
        })
    rows.sort(key=lambda r: -r["post_mean"])
    print(f"within-config SD = {sw:.4f} (df={df}); prior N({M0},{S0}); tau={TAU}")
    print(f"{'config':<34}{'readings':<26}{'mean':>6}{'sd':>6}{'P1>=.22':>9}{'P2>=.22':>9}{'P2>=.24':>9}")
    for r in rows:
        name = r["arms"][0] + (f" x{len(r['arms'])}" if len(r["arms"]) > 1 else "") + (" FAIL" * bool(r["failed"]))
        print(f"{name:<34}{','.join(f'{x:.2f}' for x in r['readings']):<26}{r['post_mean']:6.3f}{r['post_sd']:6.3f}"
              f"{r['P1 k>=13 (0.22)']:9.3f}{r['P2 k>=13 (0.22)']:9.3f}{r['P2 k>=14 (0.24)']:9.3f}")

    t = THRESH["k>=13 (0.22)"]
    vo = []
    for r in rows[:9]:
        if r["sha10"] not in exclude:
            vo.append((voi(groups, sw, r["sha10"], t, exclude=exclude), r["arms"][0], r["sha10"]))
    print("\nnext-slot value of information (gain in best final-pair P>=0.22):")
    for v, arm, key in sorted(vo, reverse=True):
        print(f"  {arm:<28}{key}  +{v:.4f}")

    if a.json:
        Path(a.json).write_text(json.dumps({"within_sd": sw, "df": df, "prior": [M0, S0], "rows": rows}, indent=1))


if __name__ == "__main__":
    main()
