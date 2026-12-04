# Gemma 4 Developer Agent — Post-Mortem, Replicate Dataset & Selection Analysis

English | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md)

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)

An empirical post-mortem and reproducible dataset from **52 Kaggle submissions** (**46 valid normal-bytes runs**, including **29 byte-identical replicates across 9 fixed configurations**) in the [Google - The Gemma 4 Developer Agent Competition](https://www.kaggle.com/competitions/gemma-4-developer-agent).

## Competition Profile & Final Results

| Item | Details |
|---|---|
| **Competition** | [Google - The Gemma 4 Developer Agent Competition](https://www.kaggle.com/competitions/gemma-4-developer-agent) (Kaggle Featured · `$75,000` prize pool) |
| **Timeline & Role** | `2026-10` – `2026-12-02` · Solo competitor (`Chih-Kai Wang` / `f0909172434`) |
| **Final Private Leaderboard** | **`#3,346 / 7,142`** (`Top 46.85%`, Private score `0.13`; unselected submissions reached `0.18` Silver-line equivalent and `0.17`) |
| **Public Leaderboard Peak** | **`#62 / 7,142`** (`0.22`) |
| **Experimental Scale** | `52` formal submissions (`46` valid normal-bytes runs; `29` byte-identical SHA-256 replicates across `9` fixed configs) |
| **Published Writeup** | [Kaggle Solution Writeup (`#765064`)](https://www.kaggle.com/competitions/gemma-4-developer-agent/writeups/public-62-to-private-3346-29-identical-zip-rep) · Sources: [`WRITEUP_EN.md`](writeup/WRITEUP_EN.md) / [`WRITEUP_ZH.md`](writeup/WRITEUP_ZH.md) |

**Key Technical Takeaways:**
- Demonstrated statistically significant split overfitting across 9 replicate configs: clean `arm-hh` (`0.160` Private) beat all 15 skill/tool-augmented variants (`0.1287`, `+0.0313`, exact permutation `p = 0.0049`) and beat `arm-hh-tp` (`0.120`, zero overlap, `p = 0.0079`).
- Proved the `N = 58` truncated grid (`floor(100*k/58)/100`) on both full 7,142-team leaderboards and measured live 31B L4x4 non-determinism at `temperature = 0.0` (`0.10` vs `0.18` Public; `0.13` vs `0.18` Private).
- Open-sourced reproducible statistical analysis (`scripts/analyze_variance.py`), Bayesian shrinkage + VOI selection script (`scripts/gemma_posterior.py`), and a zero-purchased-GPU, idempotent multi-model engineering workflow.

---

## What This Adds Beyond Existing Forum Analyses

Several teams have already documented the core leaderboard variance patterns on Kaggle Discussions:
- **Board-wide rank inversion (`N = 7,238`) & 12-run variance**: Ghaisan ([`#764404`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764404))
- **`k/58` task mapping, 9 repeat draws & `3,230 B` empty-patch signature**: Alvaro Camacho De Pass ([`#764690`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764690))
- **11 repeats of 1 zip & paired offline A/B tying `0.22–0.24` public bundles**: Einbaum Xu ([`#764453`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764453))
- **35 submissions / Silver `0.18` with unmodified public baseline**: Yusuke Togashi ([`#764419`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764419))
- **Continuous-batching non-determinism at `temperature = 0.0` (4B)**: Japan OpenData Lab ([`#760014`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/760014))

This repository contributes three complementary empirical findings and open datasets:

1. **Exact Permutation Evidence of Split Overfitting (`tau_split`) Across 9 Replicate Configs (`29` runs)**
   While our clean baseline (`arm-hh`, `n=4`) held up from `0.170` Public to **`0.160`** Private (`-0.010`), adding custom skills or tool restrictions degraded Private scores despite matching or leading on Public:
   - `arm-hh` (`n=4`) vs. `arm-hh-tp` (`+ traceprobe`, `n=5`, `0.176 -> 0.120`): **`+0.0400`** higher on Private with strictly zero overlap (`p = 0.0079`, exact two-sided permutation test across `126` permutations).
   - `arm-hh` (`n=4`) vs. `arm-hhc-skill` (`+ prelocalize`, `n=7`, `0.170 -> 0.133`): **`+0.0271`** (`p = 0.0455` two-sided).
   - `arm-hh` (`n=4`) vs. all `15` skill/tool-augmented `arm-hh` variants (`hhc-skill`, `hh-tp`, `hh-rc`): **`+0.0313`** (`0.160` vs. `0.1287`, `p = 0.0049`).

2. **Post-Mortem of an Executed Pre-Registered Bayesian Final-2 Selection Rule**
   Directly extending [`#764690`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764690)'s recommendation to use pre-written rules, we release the Bayesian shrinkage + Value-of-Information script (`scripts/gemma_posterior.py`) we used mid-competition, and analyze why a strict single-run swap gate (`59176073 >= 0.20` -> replace `57646439` with `57414171`) still failed to protect against `0.13`/`0.12` on Private when paired with `2x` same-config selection.

3. **Live 31B L4x4 Confirmation of `temperature = 0.0` Variance & Full-LB `N = 58` Proof**
   - `arm-hh-t0` (`n=2`, identical ZIP at `T = 0.0`) swung by `5` tasks on Public (`0.10` vs. `0.18`) and `0.13` vs. `0.18` on Private.
   - All distinct scores across all `7,142` teams on both leaderboards fit `floor(100 * k / 58) / 100` (`N = 58` per split), ruling out `round(k / 60, 2)` on both full histograms.

4. **AI-Agent Engineering Workflow & Zero-Purchased-GPU Footprint**
   - Cross-model builder-vs-reviewer workflow across consumer coding-agent subscriptions (Claude, Codex, Gemini/Antigravity), idempotent submission locking (`attempt.json`), browser DOM `2/2` readback, and zero purchased GPU clusters (relying on Kaggle free weekly GPU quota for early Oct dev checks, free trial/Colab credits, and a local laptop for Python simulations; see [`WRITEUP_EN.md`](writeup/WRITEUP_EN.md#5-ai-agent-workflow--resource-footprint)).

---

## Byte-Identical Replicate Summary (`29` Runs Across `9` Configs)

| Config Group (Identical SHA-256) | `n` | Public Scores | Public Mean (SD) | Private Scores | Private Mean (SD) | Mean Shift (`Priv - Pub`) |
|---|---:|---|---|---|---|---:|
| `arm-hh` (clean baseline) | 4 | `0.18, 0.18, 0.15, 0.17` | `0.170` (`0.014`) | `0.17, 0.15, 0.17, 0.15` | `0.160` (`0.011`) | `-0.010` |
| `arm-hh-t0` (`temp=0.0`) | 2 | `0.18, 0.10` | `0.140` (`0.057`) | `0.18, 0.13` | `0.155` (`0.035`) | `+0.015` |
| `arm-cave` | 2 | `0.18, 0.15` | `0.165` (`0.021`) | `0.17, 0.13` | `0.150` (`0.028`) | `-0.015` |
| `arm-hhc-skill` (`+ prelocalize`) | 7 | `0.22, 0.20, 0.15, 0.17, 0.17, 0.15, 0.13` | `0.170` (`0.031`) | `0.13, 0.12, 0.12, 0.13, 0.13, 0.13, 0.17` | `0.133` (`0.017`) | `-0.037` |
| `arm-hh-rc` (`run_command`-only) | 3 | `0.17, 0.17, 0.17` | `0.170` (`0.000`) | `0.13, 0.15, 0.12` | `0.133` (`0.015`) | `-0.037` |
| `arm-hh-no-c12` | 2 | `0.17, 0.13` | `0.150` (`0.028`) | `0.12, 0.13` | `0.125` (`0.007`) | `-0.025` |
| `arm-hh-tp` (`+ traceprobe`) | 5 | `0.20, 0.17, 0.17, 0.17, 0.17` | `0.176` (`0.013`) | `0.10, 0.13, 0.12, 0.13, 0.12` | `0.120` (`0.012`) | `-0.056` |
| `arm-hh-clean` (`120s`, `45` turns) | 2 | `0.15, 0.18` | `0.165` (`0.021`) | `0.10, 0.13` | `0.115` (`0.021`) | `-0.050` |
| `arm-hh-c14` (`max_tool_calls=14`) | 2 | `0.15, 0.10` | `0.125` (`0.035`) | `0.08, 0.13` | `0.105` (`0.035`) | `-0.020` |

Across all `46` valid normal-bytes runs: Public mean `0.1539` (`SD = 0.0274`), Private mean `0.1274` (`SD = 0.0251`), Pearson `r = +0.3035` (`Spearman rho = +0.2471`). Within-config centered correlation is `r = -0.0933` (`pooled within-config SD = 0.0258` Public, `0.0187` Private, `df = 20`).

---

## Visualizations

![Public vs Private Scatter](figures/public_vs_private_scatter.png)

![Byte-Identical Replicate Groups](figures/replicate_config_shift.png)

![arm-hhc-skill 7 Pulls & All 1,035 Pairs](figures/portfolio_and_hhc_runs.png)

![Workflow Guardrails & Compute Footprint](figures/workflow_guardrails.png)

---

## Repository Structure

```text
.
├── README.md                            # English README
├── README.zh-CN.md                      # 简体中文 README
├── README.zh-TW.md                      # 繁體中文 README
├── LICENSE                              # Apache-2.0
├── data/
│   ├── submissions_summary.csv          # All 52 submissions + 1 dropped slot with public/private scores & total_bytes
│   ├── leaderboard_distribution.json    # Aggregate public & private histograms across 7,142 teams
│   └── analysis_results.json            # Machine-readable output from analyze_variance.py
├── figures/
│   ├── public_vs_private_scatter.png
│   ├── replicate_config_shift.png
│   ├── portfolio_and_hhc_runs.png
│   └── workflow_guardrails.png
├── scripts/
│   ├── analyze_variance.py              # Reproduces all stats, permutation tests, and charts
│   └── gemma_posterior.py               # Bayesian shrinkage + VOI script used during the competition
├── configs/
│   ├── eval_config.yaml                 # Reference evaluation limits (8 min/task, 28 tool calls)
│   ├── sampling.yaml                    # Generation config (T=0.2, top_p=0.95, thinking_budget=4096)
│   ├── arm-c/                           # Standalone baseline harness & prompt (0.15 pub / 0.12 priv)
│   └── skills/
│       ├── prelocalize/                 # Call-1 deterministic grep pre-localization skill
│       └── traceprobe/                  # Failing pytest/python stack & trace probe skill
└── writeup/
    ├── WRITEUP_EN.md                    # English Kaggle Discussion post-mortem
    └── WRITEUP_ZH.md                    # Chinese technical post-mortem
```

---

## Reproducing the Analysis

Requires Python 3.10+ with `matplotlib` and `numpy`:

```bash
python3 scripts/analyze_variance.py
python3 scripts/gemma_posterior.py --s0 0.011 --tau 0.0
python3 scripts/gemma_posterior.py --s0 0.02 --tau 0.02
```

## Scope & Data Notice

This repository contains only aggregate leaderboard histograms, our own submission metadata (`submissions_summary.csv`), statistical/Bayesian analysis scripts, and self-authored configs/skills. It contains **no** competition task descriptions, hidden test data, gold patches, or credentials.
