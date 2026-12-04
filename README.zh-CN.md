# Gemma 4 Developer Agent — 赛后复盘、同字节重复提交数据集与双选分析

[English](README.md) | 简体中文 | [繁體中文](README.zh-TW.md)

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)

本仓库整理自 [Google - The Gemma 4 Developer Agent Competition](https://www.kaggle.com/competitions/gemma-4-developer-agent) 的 **52 次正式提交记录**（其中 **46 次为正常输出有效提交**，包含 **横跨 9 种固定配置的 29 次完全同字节（同 SHA-256）重复提交**），提供可完整复现的统计检验脚本、公私榜汇总分布与自研配置。

## 赛事履历与最终成绩

| 项目 | 详情 |
|---|---|
| **比赛名称** | [Google - The Gemma 4 Developer Agent Competition](https://www.kaggle.com/competitions/gemma-4-developer-agent)（Kaggle Featured · 总奖金 `$75,000`） |
| **参赛时间与身份** | `2026-10` – `2026-12-02` · 单人参赛（`Chih-Kai Wang` / `f0909172434`） |
| **最终私榜成绩** | **`#3,346 / 7,142`**（`Top 46.85%`，私榜 `0.13`；未勾选提交最高达私榜 `0.18` 银牌线与 `0.17`） |
| **公榜峰值排名** | **`#62 / 7,142`**（`0.22`） |
| **实验规模** | `52` 次正式提交（`46` 次正常输出有效提交；横跨 `9` 种固定配置的 `29` 次同 SHA-256 重复提交） |
| **官方 Writeup** | [Kaggle Solution Writeup (`#765064`)](https://www.kaggle.com/competitions/gemma-4-developer-agent/writeups/public-62-to-private-3346-29-identical-zip-rep) · 原稿：[`WRITEUP_EN.md`](writeup/WRITEUP_EN.md) / [`WRITEUP_ZH.md`](writeup/WRITEUP_ZH.md) |

**核心技术总结（简历速查）：**
- 在 9 组同字节重复配置上证实了统计显著的跨分割过拟合：简洁基准 `arm-hh`（私榜 `0.160`）显著优于全部 15 次加装 Skill／工具限制的变体（`0.1287`，`+0.0313`，精确置换检验 `p = 0.0049`），且与 `arm-hh-tp`（`0.120`）完全零重叠（`p = 0.0079`）。
- 在两份完整 7,142 队排行榜上证明每半 `N = 58` 题的截断格点规则（`floor(100*k/58)/100`），并实测了线上 31B L4x4 在 `temperature = 0.0` 下的非决定性波动（公榜 `0.10` vs `0.18`、私榜 `0.13` vs `0.18`）。
- 开源可复现统计分析脚本（`scripts/analyze_variance.py`）、赛中实际执行的贝叶斯收缩 + VOI 选单脚本（`scripts/gemma_posterior.py`），以及零加购 GPU 集群的幂等跨模型 AI 工程管线。

---

## 本仓库相对已有论坛复盘的补充贡献

赛后讨论区已有数篇团队写得非常扎实的方差与榜单分析：
- **全榜 `7,238` 队公私榜排名倒挂与单包 12 次重跑方差**: Ghaisan ([`#764404`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764404))
- **`k/58` 题数映射、3 套近似配置 9 次重复与 `3,230 B` 空输出健康检查**: Alvaro Camacho De Pass ([`#764690`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764690))
- **单包 11 次重跑与离线配对 A/B（证明公榜 `0.22–0.24` 公开包在 1 个标准误内打平）**: Einbaum Xu ([`#764453`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764453))
- **35 次提交、靠原生公开基准拿到私榜 `0.18`（第 107 名银牌）**: Yusuke Togashi ([`#764419`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764419))
- **本地 4B 模型在 `temperature = 0.0` 下的连续批处理非决定性**: Japan OpenData Lab ([`#760014`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/760014))

为避免重复造轮子，本仓库重点提供以下三项互补的实证证据与开源工具：

1. **横跨 9 种固定配置（`29` 次同字节重跑）的跨分割过拟合（`tau_split`）显著性检验**
   简洁基准 `arm-hh`（`n=4`）从公榜均值 `0.170` 维持到私榜 **`0.160`**（`-0.010`），而加装自定义 Skill 或收紧工具限制的变体在公榜持平或略高，在私榜却显著退步：
   - `arm-hh`（`n=4`）vs. `arm-hh-tp`（`+ traceprobe`，`n=5`，`0.176 -> 0.120`）：私榜高出 **`+0.0400`**，两组数据完全零重叠（在 `126` 种置换中双尾精确置换检验 `p = 0.0079`）。
   - `arm-hh`（`n=4`）vs. `arm-hhc-skill`（`+ prelocalize`，`n=7`，`0.170 -> 0.133`）：私榜高出 **`+0.0271`**（双尾 `p = 0.0455`）。
   - `arm-hh`（`n=4`）vs. 全部 `15` 次加装 Skill／工具修改变体（`hhc-skill`、`hh-tp`、`hh-rc`）：私榜高出 **`+0.0313`**（`0.160` vs. `0.1287`，`p = 0.0049`）。

2. **赛中实际执行的「预注册贝叶斯双选规则」事后复盘**
   直接呼应 [`#764690`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764690) 关于「提前写好选单规则」的建议：我们公开赛中实际使用的贝叶斯收缩＋信息价值脚本（`scripts/gemma_posterior.py`），复盘为何严格执行预注册替换门槛（`59176073 >= 0.20` 才将 `57646439` 换为 `57414171`）仍因单次门控检验力不足而停留在 `0.13`/`0.12`。

3. **线上 31B L4x4 对 `temperature = 0.0` 非决定性的实测与全榜 `N = 58` 格点证明**
   - `arm-hh-t0`（`n=2`，完全同字节 `T = 0.0`）公榜震荡 5 题（`0.10` vs. `0.18`），私榜亦为 `0.13` vs. `0.18`。
   - 全场 `7,142` 支队伍在公榜与私榜出现的所有分数均精确吻合 `floor(100 * k / 58) / 100`（每半 `N = 58` 题），在完整直方图上排除 `round(k / 60, 2)`。

4. **AI 代理工程管线与零加购 GPU 资源实况**
   - 在一般消费级 AI 编程订阅（Claude、Codex、Gemini／Antigravity）之间实施跨模型「实现 vs. 独立审查」，配合 `attempt.json` 幂等提交锁与浏览器 DOM `2/2` 读回；全程零加购 GPU 集群（仅使用 Kaggle 免费每周配额、早期试用／Colab 额度及本地笔记本跑轻量 Python 模拟，详见 [`WRITEUP_ZH.md`](writeup/WRITEUP_ZH.md#5-ai-代理協作流程與資源消耗實況)）。

---

## 9 组同字节重复提交汇总（共 `29` 次）

| 配置组（完全同 SHA-256） | 次数 `n` | 公榜逐次分数 | 公榜均值 (SD) | 私榜逐次分数 | 私榜均值 (SD) | 平均落差 (`私 - 公`) |
|---|---:|---|---|---|---|---:|
| `arm-hh`（简洁基准） | 4 | `0.18, 0.18, 0.15, 0.17` | `0.170` (`0.014`) | `0.17, 0.15, 0.17, 0.15` | `0.160` (`0.011`) | `-0.010` |
| `arm-hh-t0` (`temp=0.0`) | 2 | `0.18, 0.10` | `0.140` (`0.057`) | `0.18, 0.13` | `0.155` (`0.035`) | `+0.015` |
| `arm-cave` | 2 | `0.18, 0.15` | `0.165` (`0.021`) | `0.17, 0.13` | `0.150` (`0.028`) | `-0.015` |
| `arm-hhc-skill` (`+ prelocalize`) | 7 | `0.22, 0.20, 0.15, 0.17, 0.17, 0.15, 0.13` | `0.170` (`0.031`) | `0.13, 0.12, 0.12, 0.13, 0.13, 0.13, 0.17` | `0.133` (`0.017`) | `-0.037` |
| `arm-hh-rc`（仅 `run_command` 编辑） | 3 | `0.17, 0.17, 0.17` | `0.170` (`0.000`) | `0.13, 0.15, 0.12` | `0.133` (`0.015`) | `-0.037` |
| `arm-hh-no-c12` | 2 | `0.17, 0.13` | `0.150` (`0.028`) | `0.12, 0.13` | `0.125` (`0.007`) | `-0.025` |
| `arm-hh-tp` (`+ traceprobe`) | 5 | `0.20, 0.17, 0.17, 0.17, 0.17` | `0.176` (`0.013`) | `0.10, 0.13, 0.12, 0.13, 0.12` | `0.120` (`0.012`) | `-0.056` |
| `arm-hh-clean` (`120s`, `45` turns) | 2 | `0.15, 0.18` | `0.165` (`0.021`) | `0.10, 0.13` | `0.115` (`0.021`) | `-0.050` |
| `arm-hh-c14` (`max_tool_calls=14`) | 2 | `0.15, 0.10` | `0.125` (`0.035`) | `0.08, 0.13` | `0.105` (`0.035`) | `-0.020` |

在全部 `46` 次正常输出有效提交中：公榜均值 `0.1539`（`SD = 0.0274`），私榜均值 `0.1274`（`SD = 0.0251`），Pearson `r = +0.3035`（Spearman `rho = +0.2471`）；组内去均值后的公私榜相关系数为 `r = -0.0933`（组内合并标准差：公榜 `0.0258`、私榜 `0.0187`，`df = 20`）。

---

## 可视化图表

![Public vs Private Scatter](figures/public_vs_private_scatter.png)

![Byte-Identical Replicate Groups](figures/replicate_config_shift.png)

![arm-hhc-skill 7 Pulls & All 1,035 Pairs](figures/portfolio_and_hhc_runs.png)

![Workflow Guardrails & Compute Footprint](figures/workflow_guardrails.png)

---

## 仓库目录结构

```text
.
├── README.md                            # English README
├── README.zh-CN.md                      # 简体中文 README
├── README.zh-TW.md                      # 繁體中文 README
├── LICENSE                              # Apache-2.0
├── data/
│   ├── submissions_summary.csv          # 52 次提交 + 1 次未送出空槽的公私榜分数与 total_bytes
│   ├── leaderboard_distribution.json    # 全场 7,142 队公私榜聚合分数直方图
│   └── analysis_results.json            # analyze_variance.py 输出的机器可读结果
├── figures/
│   ├── public_vs_private_scatter.png
│   ├── replicate_config_shift.png
│   ├── portfolio_and_hhc_runs.png
│   └── workflow_guardrails.png
├── scripts/
│   ├── analyze_variance.py              # 复现全部统计量、置换检验与图表
│   └── gemma_posterior.py               # 赛中使用的贝叶斯收缩 + VOI 脚本
├── configs/
│   ├── eval_config.yaml                 # 参考评测预算（8 分钟/题、28 次工具调用）
│   ├── sampling.yaml                    # 生成参数（T=0.2, top_p=0.95, thinking_budget=4096）
│   ├── arm-c/                           # 独立自研基准 harness 与提示词（公 0.15 / 私 0.12）
│   └── skills/
│       ├── prelocalize/                 # 第 1 步确定性 grep 预定位 skill
│       └── traceprobe/                  # 失败 pytest/python 栈与局部变量探针 skill
└── writeup/
    ├── WRITEUP_EN.md                    # 英文 Kaggle Discussion 复盘稿
    └── WRITEUP_ZH.md                    # 中文技术复盘稿
```

---

## 本地复现方式

需要 Python 3.10+ 以及 `matplotlib`、`numpy`：

```bash
python3 scripts/analyze_variance.py
python3 scripts/gemma_posterior.py --s0 0.011 --tau 0.0
python3 scripts/gemma_posterior.py --s0 0.02 --tau 0.02
```

## 数据范围与合规说明

本仓库仅包含聚合榜单直方图、本队提交元数据（`submissions_summary.csv`）、统计／贝叶斯分析脚本以及原创配置与 Skill 代码；**不包含**任何比赛题目文本、隐藏测试集、标准补丁或凭据。
