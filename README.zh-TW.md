# Gemma 4 Developer Agent — 賽後復盤、同位元組重複提交資料集與雙選分析

[English](README.md) | [简体中文](README.zh-CN.md) | 繁體中文

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)

本倉庫整理自 [Google - The Gemma 4 Developer Agent Competition](https://www.kaggle.com/competitions/gemma-4-developer-agent) 的 **52 筆正式提交紀錄**（其中 **46 筆為正常輸出有效提交**，包含 **橫跨 9 種固定設定的 29 筆完全同 bytes（同 SHA-256）重複提交**），提供可完整重現的統計檢定腳本、公私榜彙總分佈與自研設定檔。

## 賽事履歷與最終成績

| 項目 | 詳情 |
|---|---|
| **比賽名稱** | [Google - The Gemma 4 Developer Agent Competition](https://www.kaggle.com/competitions/gemma-4-developer-agent)（Kaggle Featured · 總獎金 `$75,000`） |
| **參賽時間與身分** | `2026-10` – `2026-12-02` · 單人參賽（`Chih-Kai Wang` / `f0909172434`） |
| **最終私榜成績** | **`#3,346 / 7,142`**（`Top 46.85%`，私榜 `0.13`；未勾選提交最高達私榜 `0.18` 銀牌線與 `0.17`） |
| **公榜峰值排名** | **`#62 / 7,142`**（`0.22`） |
| **實驗規模** | `52` 筆正式提交（`46` 筆正常輸出有效提交；橫跨 `9` 種固定設定的 `29` 筆同 SHA-256 重複提交） |
| **官方 Writeup** | [Kaggle Solution Writeup (`#765064`)](https://www.kaggle.com/competitions/gemma-4-developer-agent/writeups/public-62-to-private-3346-29-identical-zip-rep) · 原稿：[`WRITEUP_EN.md`](writeup/WRITEUP_EN.md) / [`WRITEUP_ZH.md`](writeup/WRITEUP_ZH.md) |

**核心技術總結（履歷速查）：**
- 在 9 組同 bytes 重複設定上證實統計顯著的跨分割過擬合：簡潔基準 `arm-hh`（私榜 `0.160`）顯著優於全部 15 次加裝 Skill／工具限制的變體（`0.1287`，`+0.0313`，精確置換檢定 `p = 0.0049`），且與 `arm-hh-tp`（`0.120`）完全零重疊（`p = 0.0079`）。
- 在兩份完整 7,142 隊排行榜上證明每半 `N = 58` 題的截斷格點規則（`floor(100*k/58)/100`），並實測線上 31B L4x4 在 `temperature = 0.0` 下的非決定性波動（公榜 `0.10` vs `0.18`、私榜 `0.13` vs `0.18`）。
- 開源可重現統計分析腳本（`scripts/analyze_variance.py`）、賽中實際執行的貝氏收縮 + VOI 選單腳本（`scripts/gemma_posterior.py`），以及零加購 GPU 叢集的冪等跨模型 AI 工程管線。

---

## 本倉庫相對已有論壇復盤的補充貢獻

賽後討論區已有數支隊伍發表了非常紮實的變異數與榜單分析：
- **全場 `7,238` 隊公私榜排名倒掛與單包 12 次重跑變異**：Ghaisan ([`#764404`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764404))
- **`k/58` 題數對映、3 套近似設定 9 次重複與 `3,230 B` 空輸出健康檢查**：Alvaro Camacho De Pass ([`#764690`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764690))
- **單包 11 次重跑與離線配對 A/B（證明公榜 `0.22–0.24` 公開包在 1 個標準誤內打平）**：Einbaum Xu ([`#764453`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764453))
- **35 次提交、靠原生公開基準拿到私榜 `0.18`（第 107 名銀牌）**：Yusuke Togashi ([`#764419`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764419))
- **本地 4B 模型在 `temperature = 0.0` 下的連續批處理非決定性**：Japan OpenData Lab ([`#760014`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/760014))

為避免重複敘述，本倉庫重點提供以下三項互補的實證證據與開源工具：

1. **橫跨 9 種固定設定（`29` 次同 bytes 重跑）的跨分割過擬合（`tau_split`）顯著性檢定**
   簡潔基準 `arm-hh`（`n=4`）從公榜均值 `0.170` 維持到私榜 **`0.160`**（`-0.010`），而加裝自訂 Skill 或限縮工具的變體在公榜持平或略高，在私榜卻顯著退步：
   - `arm-hh`（`n=4`）vs. `arm-hh-tp`（`+ traceprobe`，`n=5`，`0.176 -> 0.120`）：私榜高出 **`+0.0400`**，兩組數據完全零重疊（在 `126` 種置換中雙尾精確置換檢定 `p = 0.0079`）。
   - `arm-hh`（`n=4`）vs. `arm-hhc-skill`（`+ prelocalize`，`n=7`，`0.170 -> 0.133`）：私榜高出 **`+0.0271`**（雙尾 `p = 0.0455`）。
   - `arm-hh`（`n=4`）vs. 全部 `15` 次加裝 Skill／工具修改變體（`hhc-skill`、`hh-tp`、`hh-rc`）：私榜高出 **`+0.0313`**（`0.160` vs. `0.1287`，`p = 0.0049`）。

2. **賽中實際執行的「預註冊貝氏雙選規則」事後復盤**
   直接呼應 [`#764690`](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764690) 關於「事前訂好選單規則」的建議：我們公開賽中實際使用的貝氏收縮＋資訊價值腳本（`scripts/gemma_posterior.py`），復盤為何嚴格執行預註冊替換門檻（`59176073 >= 0.20` 才將 `57646439` 換為 `57414171`）仍因單次門檻檢定力不足而停留在 `0.13`/`0.12`。

3. **線上 31B L4x4 對 `temperature = 0.0` 非決定性的實測與全榜 `N = 58` 格點證明**
   - `arm-hh-t0`（`n=2`，完全同 bytes `T = 0.0`）公榜震盪 5 題（`0.10` vs. `0.18`），私榜亦為 `0.13` vs. `0.18`。
   - 全場 `7,142` 支隊伍在公榜與私榜出現的所有分數皆精確吻合 `floor(100 * k / 58) / 100`（每半 `N = 58` 題），在完整直方圖上排除 `round(k / 60, 2)`。

4. **AI 代理工程管線與零加購 GPU 資源實況**
   - 在一般消費級 AI 寫碼訂閱（Claude、Codex、Gemini／Antigravity）之間實施跨模型「實作 vs. 獨立審查」，配合 `attempt.json` 冪等提交鎖與瀏覽器 DOM `2/2` 讀回；全程零加購 GPU 叢集（僅使用 Kaggle 免費每週配額、早期試用／Colab 額度及本地筆電跑輕量 Python 模擬，詳見 [`WRITEUP_ZH.md`](writeup/WRITEUP_ZH.md#5-ai-代理協作流程與資源消耗實況)）。

---

## 9 組同 bytes 重複提交彙總（共 `29` 次）

| 設定組別（完全同 SHA-256） | 次數 `n` | 公榜逐次分數 | 公榜均值 (SD) | 私榜逐次分數 | 私榜均值 (SD) | 平均落差 (`私 - 公`) |
|---|---:|---|---|---|---|---:|
| `arm-hh`（簡潔基準） | 4 | `0.18, 0.18, 0.15, 0.17` | `0.170` (`0.014`) | `0.17, 0.15, 0.17, 0.15` | `0.160` (`0.011`) | `-0.010` |
| `arm-hh-t0` (`temp=0.0`) | 2 | `0.18, 0.10` | `0.140` (`0.057`) | `0.18, 0.13` | `0.155` (`0.035`) | `+0.015` |
| `arm-cave` | 2 | `0.18, 0.15` | `0.165` (`0.021`) | `0.17, 0.13` | `0.150` (`0.028`) | `-0.015` |
| `arm-hhc-skill` (`+ prelocalize`) | 7 | `0.22, 0.20, 0.15, 0.17, 0.17, 0.15, 0.13` | `0.170` (`0.031`) | `0.13, 0.12, 0.12, 0.13, 0.13, 0.13, 0.17` | `0.133` (`0.017`) | `-0.037` |
| `arm-hh-rc`（僅 `run_command` 編輯） | 3 | `0.17, 0.17, 0.17` | `0.170` (`0.000`) | `0.13, 0.15, 0.12` | `0.133` (`0.015`) | `-0.037` |
| `arm-hh-no-c12` | 2 | `0.17, 0.13` | `0.150` (`0.028`) | `0.12, 0.13` | `0.125` (`0.007`) | `-0.025` |
| `arm-hh-tp` (`+ traceprobe`) | 5 | `0.20, 0.17, 0.17, 0.17, 0.17` | `0.176` (`0.013`) | `0.10, 0.13, 0.12, 0.13, 0.12` | `0.120` (`0.012`) | `-0.056` |
| `arm-hh-clean` (`120s`, `45` turns) | 2 | `0.15, 0.18` | `0.165` (`0.021`) | `0.10, 0.13` | `0.115` (`0.021`) | `-0.050` |
| `arm-hh-c14` (`max_tool_calls=14`) | 2 | `0.15, 0.10` | `0.125` (`0.035`) | `0.08, 0.13` | `0.105` (`0.035`) | `-0.020` |

在全部 `46` 次正常輸出有效提交中：公榜均值 `0.1539`（`SD = 0.0274`），私榜均值 `0.1274`（`SD = 0.0251`），Pearson `r = +0.3035`（Spearman `rho = +0.2471`）；組內去均值後的公私榜相關係數為 `r = -0.0933`（組內合併標準差：公榜 `0.0258`、私榜 `0.0187`，`df = 20`）。

---

## 視覺化圖表

![Public vs Private Scatter](figures/public_vs_private_scatter.png)

![Byte-Identical Replicate Groups](figures/replicate_config_shift.png)

![arm-hhc-skill 7 Pulls & All 1,035 Pairs](figures/portfolio_and_hhc_runs.png)

![Workflow Guardrails & Compute Footprint](figures/workflow_guardrails.png)

---

## 倉庫目錄結構

```text
.
├── README.md                            # English README
├── README.zh-CN.md                      # 简体中文 README
├── README.zh-TW.md                      # 繁體中文 README
├── LICENSE                              # Apache-2.0
├── data/
│   ├── submissions_summary.csv          # 52 筆提交 + 1 筆未送出空槽的公私榜分數與 total_bytes
│   ├── leaderboard_distribution.json    # 全場 7,142 隊公私榜彙總分數直方圖
│   └── analysis_results.json            # analyze_variance.py 輸出的機器可讀結果
├── figures/
│   ├── public_vs_private_scatter.png
│   ├── replicate_config_shift.png
│   ├── portfolio_and_hhc_runs.png
│   └── workflow_guardrails.png
├── scripts/
│   ├── analyze_variance.py              # 重現全部統計量、置換檢定與圖表
│   └── gemma_posterior.py               # 賽中使用的貝氏收縮 + VOI 腳本
├── configs/
│   ├── eval_config.yaml                 # 參考評測預算（8 分鐘/題、28 次工具呼叫）
│   ├── sampling.yaml                    # 生成參數（T=0.2, top_p=0.95, thinking_budget=4096）
│   ├── arm-c/                           # 獨立自研基準 harness 與提示詞（公 0.15 / 私 0.12）
│   └── skills/
│       ├── prelocalize/                 # 第 1 步決定性 grep 預定位 skill
│       └── traceprobe/                  # 失敗 pytest/python 堆疊與區域變數探針 skill
└── writeup/
    ├── WRITEUP_EN.md                    # 英文 Kaggle Discussion 復盤稿
    └── WRITEUP_ZH.md                    # 中文技術復盤稿
```

---

## 本地重現方式

需要 Python 3.10+ 以及 `matplotlib`、`numpy`：

```bash
python3 scripts/analyze_variance.py
python3 scripts/gemma_posterior.py --s0 0.011 --tau 0.0
python3 scripts/gemma_posterior.py --s0 0.02 --tau 0.02
```

## 資料範圍與合規說明

本倉庫僅包含彙總榜單直方圖、本隊提交中繼資料（`submissions_summary.csv`）、統計／貝氏分析腳本以及原創設定與 Skill 程式碼；**不包含**任何比賽題目文本、隱藏測試集、標準補丁或憑證。
