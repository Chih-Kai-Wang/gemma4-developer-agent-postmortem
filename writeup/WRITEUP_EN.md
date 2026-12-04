# Public #62 (0.22) to Private #3,346 (0.13): 29 identical-zip repeats across 9 configs

Thanks to the hosts and to everyone who already posted detailed variance analyses after the deadline. Ghaisan ([#764404](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764404)), Alvaro Camacho De Pass ([#764690](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764690)), Einbaum Xu ([#764453](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764453)), Yusuke Togashi ([#764419](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764419)), and Japan OpenData Lab ([#760014](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/760014)) already covered board-wide shake-up, single-config noise, and the `3,230 B` empty-patch check, so we link to their posts rather than repeating that background.

We placed #62 out of 7,142 on Public LB (`0.22` and `0.20`, both from `arm-hhc-skill`) and dropped to #3,346 (`0.13`, 46.85%) on Private LB. Our two selected submissions (`57613013` and `57646439`) scored `0.13` and `0.12` on Private, while five unselected runs reached `0.17–0.18` (Silver cutoff ~#357 and Bronze cutoff ~#714 both sat at `0.17`):

- `58073595` (`arm-hh-t0`, Nov 7): `0.18` Public -> `0.18` Private
- `57139793` (`arm-hh`, Oct 13): `0.18` Public -> `0.17` Private
- `57414171` (`arm-cave`, Oct 20): `0.18` Public -> `0.17` Private
- `57554316` (`arm-hh-r3`, Oct 23): `0.15` Public -> `0.17` Private
- `59041172` (`arm-hhc-skill-r7`, Nov 28): `0.13` Public -> `0.17` Private

By late October our local experiments were not beating the clean public baseline, and queues had grown past 24 hours. We spent most of November's daily slots re-uploading existing ZIPs with the exact same SHA-256 hash. Out of 52 total submissions, 46 were valid normal-bytes runs (`total_bytes > 10,000`, `public_score >= 0.05`), and 29 of those were exact byte-identical repeats across 9 fixed configurations.

## Confirming the basics across all 7,142 teams

Across all 7,142 teams on both leaderboards, every score fits `floor(100 * k / 58) / 100`. `round(k / 60, 2)` fails on both full histograms, and `0.19` and `0.21` never appear anywhere.

![Public vs. Private Score Across 46 Valid Submissions](../figures/public_vs_private_scatter.png)

Across our 46 valid runs, mean Public score was `0.1539` and mean Private score was `0.1274` (`r = +0.3035`, `rho = +0.2471`). Within a fixed configuration (`df = 20`), pooled within-config SD was `0.0258` on Public and `0.0187` on Private, and Public vs. Private residuals correlated at `r = -0.0933`.

We also saw the `temperature = 0.0` non-determinism from `#760014` show up on the official 31B L4x4 cluster. Two byte-identical runs of `arm-hh-t0` (`temperature = 0.0`) scored `0.10` (`6/58`) and `0.18` (`11/58`) on Public, and `0.13` (`8/58`) and `0.18` (`11/58`) on Private.

## Custom skills overfitted the Public split

Yusuke Togashi (`#764419`) noted that extra prompt rules and a repo-locator skill stayed within noise and that the unmodified baseline had his highest private average. Our 29 byte-identical repeats across 9 configs let us test that directly.

![Byte-Identical Replicate Groups: Public vs. Private](../figures/replicate_config_shift.png)

| Config (Identical SHA-256) | Change vs. Baseline (`arm-hh`) | `n` | Pub Mean (SD) | Priv Mean (SD) | Shift (`Priv - Pub`) |
|---|---|---:|---|---|---:|
| `arm-hh` | Clean public contract-first baseline | 4 | `0.170` (`0.014`) | `0.160` (`0.011`) | `-0.010` |
| `arm-hh-t0` | `temperature = 0.0` | 2 | `0.140` (`0.057`) | `0.155` (`0.035`) | `+0.015` |
| `arm-cave` | Public caveman-thinking fork | 2 | `0.165` (`0.021`) | `0.150` (`0.028`) | `-0.015` |
| `arm-hhc-skill` | + Call-1 deterministic grep (`prelocalize`) | 7 | `0.170` (`0.031`) | `0.133` (`0.017`) | `-0.037` |
| `arm-hh-rc` | Edits restricted to `run_command` only | 3 | `0.170` (`0.000`) | `0.133` (`0.015`) | `-0.037` |
| `arm-hh-no-c12` | Removed call-12 forced-edit rule | 2 | `0.150` (`0.028`) | `0.125` (`0.007`) | `-0.025` |
| `arm-hh-tp` | + Failure stack/locals probe (`traceprobe`) | 5 | `0.176` (`0.013`) | `0.120` (`0.012`) | `-0.056` |
| `arm-hh-clean` | 120s command cap, 45 turns | 2 | `0.165` (`0.021`) | `0.115` (`0.021`) | `-0.050` |
| `arm-hh-c14` | Capped `max_tool_calls = 14` | 2 | `0.125` (`0.035`) | `0.105` (`0.035`) | `-0.020` |

On Public, adding `traceprobe` (`arm-hh-tp`) actually had our highest mean (`0.176`). On Private, `arm-hh` stayed at `0.160` (`[0.15, 0.15, 0.17, 0.17]`) while `arm-hh-tp` dropped to `0.120` (`[0.10, 0.12, 0.12, 0.13, 0.13]`). With zero overlap between the two sets, an exact permutation test gives two-sided `p = 0.0079` (`1 / C(9, 4)`), and `p = 0.0079` on the `Private - Public` drop as well.

Comparing `arm-hh` against `arm-hhc-skill` gives `+0.0271` on Private (`p = 0.0455` two-sided). Comparing `arm-hh` against all 15 skill/tool-modified `arm-hh` runs (`hhc-skill`, `hh-tp`, `hh-rc`) gives `+0.0313` (`0.160` vs. `0.1287`, `p = 0.0049`).

Our own October paired check on a local dev subset had already shown `arm-hhc-skill` trailing `arm-hh` by 1 task (`Delta = -1.0`), and we ignored it because `0.22` and `0.20` on Public looked strong. Those extra skills and editing constraints happened to fit the 58 Public tasks while making the 31B model less reliable on unseen Private repos.

## How our pre-registered Bayesian selection rule still missed

Alvaro (`#764690`) suggested choosing finals with pre-written rules and splitting across configs. We actually tried doing both, and it is useful to look at where our version broke down.

![7 Chronological Pulls of arm-hhc-skill and All 1,035 Valid Pairs](../figures/portfolio_and_hhc_runs.png)

Mid-competition we wrote a Bayesian shrinkage and value-of-information script (`gemma_posterior.py`) to rank 2-submission pairs. We set the prior SD across configs too wide (`0.02` instead of `0.011`), which let the early `0.22` and `0.20` pulls put `arm-hhc-skill` ahead of `arm-hh`, locking both slots on `57613013 + 57646439`.

On Nov 30, after `hhc-skill` #7 (`0.13` Public, which later turned out to be the only one of the seven to score `0.17` on Private) broke our confidence in `hhc-skill`, our model flagged `arm-cave` (`57414171`, `0.18`, Oct 20) for slot 2. We pre-registered a swap gate before sending our last submission (`59176073`, a repeat of `arm-cave`): replace `57646439` with `57414171` only if `59176073 >= 0.20`. It scored `0.15` on Dec 2, so we kept `57646439` (`0.12` Private) and missed `57414171` (`0.17` Private).

| 2-Slot Selection | Submissions | Public Best | Private Best | Outcome |
|---|---|---:|---:|---|
| Actual selected (`2x hhc-skill`) | `57613013 + 57646439` | `0.22` | `0.13` | #3,346 (no medal) |
| `hhc-skill` + `arm-hh-tp` | `57613013 + 57849515` | `0.22` | `0.13` | No medal |
| `hhc-skill` + `arm-cave` | `57613013 + 57414171` (Oct 20) | `0.22` | `0.17` | Bronze / Silver cutoff |
| `hhc-skill` + `arm-hh` | `57613013 + 57139793` (Oct 13) | `0.22` | `0.17` | Early Oct 13 tie-break (Silver/Bronze) |
| `hhc-skill` + `arm-hh-t0` | `57613013 + 58073595` (Nov 7) | `0.22` | `0.18` | Silver (~top 294) |

Out of all `1,035` pairs from our 46 valid runs, `20.77%` (`215 / 1,035`) reached `>= 0.17` on Private. Gating diversification on a single noisy `N = 58` draw hitting `0.20` had too little power; pairing `57613013` with our earliest clean baseline (`57139793`, Oct 13) should have been unconditional.

## What else did not work

Our own from-scratch harness (`arm-a` to `arm-gc`) peaked at `0.15` Public / `0.12` Private (`arm-c`), with `arm-d` and `arm-f` hitting `0.13` Private. LoRA fine-tuning, E4B, and multi-agent localization never beat the clean 31B base prompt offline or on LB. Tool schemas with array-typed arguments could hang vLLM 0.19.1's Gemma 4 parser (`#760830`), so we stuck to flat primitive arguments.

## AI coding agents and compute footprint

Nir Aberman ([#764834](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764834)) already covered general human-directed AI habits, and Eduardo Rocha de Andrade ([#764759](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764759)) showed 40–87 rounds of GRPO and SFT on larger compute. Figure 4 summarizes our lightweight workflow and compute sources.

![AI-Assisted Workflow, Operational Guardrails & Compute Sources](../figures/workflow_guardrails.png)

Splitting coding and adversarial review across separate model families (Claude, Codex, and Gemini/Antigravity) caught real bugs like grid-aliasing in `gemma_posterior.py`. Still, it could not save bad judgment on its own: on Nov 22 one reviewer explicitly recommended switching slot 2 to Oct 13 `arm-hh` (`57139793`, later `0.17` Private), and our own simulation pushed us to keep `2x hhc-skill`.

On the operational side, `attempt.json` lockfiles prevented blind resends after a Nov 22 `HTTPError` mid-request, and browser DOM readback (`input[name="<id>"]`) verified the final `2/2` checkboxes after reloads because Kaggle's SDK omits `is_selected`. We spent zero dollars renting GPU clusters, relying only on Kaggle's free weekly GPU quota in October, existing free cloud trial credits and standard Colab units for early dev runs, Kaggle's scoring cluster for the 52 submissions, a local Apple Silicon laptop for Python simulations, and standard consumer AI coding subscriptions rotated across reset windows.

All 52 submission records, the `7,142`-team histograms, permutation test scripts, `gemma_posterior.py`, and our self-authored skills and configs are open-sourced at [github.com/Chih-Kai-Wang/gemma4-developer-agent-postmortem](https://github.com/Chih-Kai-Wang/gemma4-developer-agent-postmortem).
