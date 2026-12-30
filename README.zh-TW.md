# CTEM Kit

一個以 GitHub Copilot 技能與提示自動化 **Gartner CTEM（持續威脅暴露管理）** 五階段流程的工具組，並提供給 Copilot CLI 使用的選用防護層（指令審查 hook、範圍鎖、觀察—假設帳本）。

這是通用型工具組：下載後，對你已獲授權評估的目標執行 `/ctem-flow` 即可。可在一般 Linux 或 macOS 環境使用，Kali 只是選用環境之一。

**完整指南：[docs/getting-started.zh-TW.md](docs/getting-started.zh-TW.md)**

## 什麼是 CTEM？

CTEM（Continuous Threat Exposure Management，持續威脅暴露管理）是 Gartner 提出的五階段框架，用於主動管理組織的威脅暴露：

1. **範圍界定（Scoping）** — 定義範圍：資產、業務關鍵性、攻擊面邊界
2. **發現（Discovery）** — 找出暴露：漏洞、錯誤配置、攻擊面缺口
3. **優先排序（Prioritization）** — 依風險排序：可利用性 × 業務影響 × 情境
4. **驗證（Validation）** — 驗證暴露是否真實且可被利用，過濾誤報
5. **動員（Mobilization）** — 產生修復計畫、指派行動、追蹤解決進度

## 架構：Prompt + Skills + Data

| 層級 | 元件 | 用途 |
|------|------|------|
| 全域規則 | `copilot-instructions.md` | 啟用閘門 + 最精簡的 CTEM 模式規則（每次對話自動載入） |
| 流程控制 | `/ctem-flow`（prompt） | 工作階段生命週期、階段轉換、回溯檢查、報告產生 |
| 階段執行 | `/ctem-*`（skills） | 獨立的階段專屬分析邏輯 |
| 狀態治理 | `ctem-state-protocol.instructions.md` | `ctem-state.md` 的讀寫格式規則（存取狀態檔時自動載入） |
| 狀態與資料 | `ctem-state.md` | 工作階段進度的唯一真相來源 |
| 報告 | `reports/` | 工作階段報告（`sessions/`）與資產檔案（`assets/`） |

## 快速開始

### 前置需求

- [GitHub Copilot CLI](https://github.com/github/copilot-cli#installation)（受防護的自主執行），**或** [VS Code](https://code.visualstudio.com/) 搭配 GitHub Copilot Chat Agent 模式／`ctem-flow` agent（Session Target 選 Copilot，hook 同樣生效；Ask 與 Plan 無法執行指令，見 [docs/vscode-hooks.md](docs/vscode-hooks.md)，英文）
- Python 3.9+（僅標準函式庫）、`git`、`bash`
- 選用掃描工具：`nmap`、`nuclei`

### 安裝

```bash
git clone https://github.com/Rexturnull/ctem-kit.git my-assessment && cd my-assessment
python3 tests/hooks/test_fault_injection.py     # 基本檢查
```

### 使用方式

#### 方式 A：引導式流程（推薦）

1. 鎖定你獲授權測試的範圍（CLI 模式）：`scripts/ctem-scope-lock.py --target 192.0.2.10 --ports 22,80,443`
2. 啟動受防護的工作階段：`CTEM_AGENT=ctem-flow scripts/ctem-copilot.sh`（或在 VS Code Copilot Chat 開啟此資料夾）
3. 輸入：
   ```
   /ctem-flow Start a new CTEM session for target 192.0.2.10
   ```
4. 流程控制器會讀取 `ctem-state.md`，引導你完成五個階段、處理階段轉換與回溯

**VS Code：** 在 Session Target 為 Copilot 的 Agent 模式或 `ctem-flow` agent 下，agent 自行執行指令、hook 逐一審查，不需複製貼上；Ask 與 Plan 無法執行指令，請切換。

**同意分級：** 唯讀與本機指令直接執行；掃描與探測每個階段每個類別需同意一次；攻擊、利用、執行腳本檔與未分類指令每次都需你同意；破壞性或 DoS 指令一律拒絕。詳見 [docs/getting-started.zh-TW.md](docs/getting-started.zh-TW.md#5-同意分級)。

#### 方式 B：執行個別階段

你可以將任何階段作為斜線指令獨立執行：

| 指令 | 階段 | 功能 |
|------|------|------|
| `/ctem-1-scoping` | 1. 範圍界定 | 定義目標範圍與資產清冊 |
| `/ctem-2-discovery` | 2. 發現 | 解析工具輸出、識別暴露 |
| `/ctem-3-prioritization` | 3. 優先排序 | 依風險評分和排序暴露 |
| `/ctem-4-validation` | 4. 驗證 | 驗證可利用性、過濾誤報 |
| `/ctem-5-mobilization` | 5. 動員 | 產生修復計畫和行動項目 |

> **注意**：單獨執行階段時，你需要自行管理階段順序並更新 `ctem-state.md`。使用方式 A 時，`/ctem-flow` 會自動處理。

#### 方式 C：恢復工作階段

如果你中途停止了工作階段：

1. 開啟 Copilot Chat
2. 輸入：
   ```
   /ctem-flow 繼續
   ```
3. 流程控制器會讀取 `ctem-state.md` 並從上次中斷的地方繼續

#### 常用指令

| 你想做什麼 | 輸入什麼 |
|-----------|---------|
| 啟動新工作階段 | `/ctem-flow 對 <目標> 啟動新會話` |
| 繼續 | `/ctem-flow 繼續` |
| 某階段完成後 | `/ctem-flow 階段完成，下一步？` |
| 重做某階段 | `/ctem-flow 回到 Validation` |
| 覆寫建議 | `/ctem-flow 跳到 Mobilization` |
| 工作階段摘要 | `/ctem-flow 摘要` |

## 專案結構

```
ctem-kit/
├── .github/
│   ├── copilot-instructions.md          # 啟用閘門 + CTEM 模式全域規則
│   ├── instructions/
│   │   └── ctem-state-protocol.instructions.md  # 狀態檔案讀寫格式規則
│   ├── prompts/
│   │   └── ctem-flow.prompt.md          # 流程控制器（工作階段生命週期、回溯、報告）
│   └── skills/
│       ├── ctem-1-scoping/SKILL.md        # 階段 1：範圍界定
│       ├── ctem-2-discovery/SKILL.md      # 階段 2：發現
│       ├── ctem-3-prioritization/SKILL.md # 階段 3：優先排序
│       ├── ctem-4-validation/SKILL.md     # 階段 4：驗證
│       └── ctem-5-mobilization/SKILL.md   # 階段 5：動員
├── reports/
│   ├── README.md                        # 報告目錄說明
│   ├── sessions/
│   │   └── TEMPLATE.md                  # 每輪工作階段報告範本
│   └── assets/
│       └── TEMPLATE.md                  # 每台機器資產檔案範本
├── .ctem/                               # Hook、帳本 schema、範圍鎖（Copilot CLI 防護層）
├── scripts/                             # ctem-copilot.sh 啟動器、ctem-scope-lock.py、ctem-ledger.py
├── tests/hooks/                         # Hook 與帳本測試
├── docs/                                # getting-started.md（含 .zh-TW 中文版）
├── ctem-state.md                        # 工作階段狀態追蹤（AI 管理）
└── README.md                            # 英文說明文件
```

### 檔案角色說明

| 檔案 | 角色 | 使用者 |
|------|------|--------|
| `copilot-instructions.md` | 啟用閘門：CTEM 規則僅在使用者進入 CTEM 情境時生效。包含最精簡的全域規則，將細節委派給 flow 和 protocol。 | AI（自動載入） |
| `ctem-state-protocol.instructions.md` | 狀態檔案格式規則：如何讀寫 `ctem-state.md`、先決條件檢查。不包含回溯邏輯或報告時機。 | AI（存取 `ctem-state.md` 時自動載入） |
| `ctem-flow.prompt.md` | 流程控制器：工作階段生命週期、階段轉換、回溯檢查、啟動保護、報告產生。唯一入口。 | 使用者透過 `/ctem-flow` 呼叫 |
| `ctem-1-scoping/SKILL.md` | 階段 1 邏輯。定義範圍、盤點資產、繪製攻擊面。 | 使用者透過 `/ctem-1-scoping` 呼叫 |
| `ctem-2-discovery/SKILL.md` | 階段 2 邏輯。解析掃描輸出、識別暴露。 | 使用者透過 `/ctem-2-discovery` 呼叫 |
| `ctem-3-prioritization/SKILL.md` | 階段 3 邏輯。評分和排序暴露。 | 使用者透過 `/ctem-3-prioritization` 呼叫 |
| `ctem-4-validation/SKILL.md` | 階段 4 邏輯。透過三模組方法驗證可利用性（推理 / 生成 / 解析）。 | 使用者透過 `/ctem-4-validation` 呼叫 |
| `ctem-5-mobilization/SKILL.md` | 階段 5 邏輯。產生修復計畫並追蹤修復進度。 | 使用者透過 `/ctem-5-mobilization` 呼叫 |
| `ctem-state.md` | 即時工作階段狀態。追蹤已完成階段、發現摘要和回溯歷史。啟動新工作階段時重置（含保護機制）。 | AI 讀寫；使用者可檢視 |
| `reports/sessions/TEMPLATE.md` | 輪次報告範本。每輪 CTEM 完成後複製並填寫。 | AI 產生；使用者可檢視 |
| `reports/assets/TEMPLATE.md` | 資產檔案範本。每台機器一份，五階段全部完成後建立/更新。 | AI 更新；使用者可檢視 |

## 資料存放位置

`ctem-state.md`（工作階段狀態）、`.ctem/ledger.json` 與 `.ctem/evidence/`（發現與原始掃描輸出，已被 git 忽略）、`.ctem/telemetry/`（hook 決策，已被 git 忽略）、`reports/sessions/` 與 `reports/assets/`（報告與資產檔案）。詳見 [docs/getting-started.zh-TW.md](docs/getting-started.zh-TW.md#6-資料存放位置)。

## 資料處理提醒

代理看到的所有內容，包括掃描輸出、服務 banner 與帳本紀錄，都會作為對話的一部分送到 Copilot 模型。請只對你已獲授權評估的目標使用本工具組，並把範圍鎖定收緊；`.ctem/`、`ctem-state.md` 與 `reports/` 視為敏感資料：含目標資料的部分已被 git 忽略，但不提交、不外流仍是你的責任。

## 執行測試

```bash
for t in tests/hooks/test_*.py; do python3 "$t" || break; done
```

## 回溯機制

不同於線性工作流程，CTEM 需要**非線性階段轉換**。例如，驗證暴露時可能發現新的攻擊面，需要重新進入發現階段。

### 運作方式

- 每個階段結束後，`/ctem-flow` 會執行**回溯檢查**
- 將新發現與 `ctem-state.md` 中前一階段的輸出進行比對
- 如需回溯，會建議回到哪個階段及原因
- 使用者也可隨時手動要求回溯
- 每個工作階段最多 **3 次回溯**，避免無限迴圈

### 回溯流程

```
範圍界定 → 發現 → 優先排序 → 驗證 ──→ 動員
                                  │
          ┌───────────────────────┘
          │（驗證時發現新暴露）
          ▼
        發現 → 優先排序 → 驗證 → 動員
```

## 擴展工具組

### 為階段技能新增細節

編輯 `.github/skills/ctem-<phase>/` 下對應的 `SKILL.md` 檔案。標有 `<!-- TODO -->` 的技能是等待完整提示實作的預留位置。

### 新增參考資料

在任何技能目錄中建立 `references/` 資料夾：

```
.github/skills/ctem-4-validation/
├── SKILL.md
└── references/
    ├── attack-path-reasoning.md
    ├── exploit-validation.md
    └── result-analysis.md
```

在 `SKILL.md` 中用相對連結引用：`[攻擊路徑推理](./references/attack-path-reasoning.md)`

### 新增素材 / 範本

在任何技能目錄中建立 `assets/` 資料夾，放置可重複使用的範本：

```
.github/skills/ctem-5-mobilization/
├── SKILL.md
└── assets/
    └── remediation-report-template.md
```

## 授權

MIT
