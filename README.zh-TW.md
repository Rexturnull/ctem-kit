# CTEM Kit

一個以 GitHub Copilot 技能與提示自動化 **Gartner CTEM（持續威脅暴露管理）** 五階段流程的工具組，並提供給 Copilot CLI 使用的選用防護層（指令審查 hook、範圍鎖、觀察—假設帳本）。

這是通用型工具組：下載後，從它建立一個專用工作區，對你已獲授權評估的目標執行 `/ctem-flow` 即可。可在一般 Linux 或 macOS 環境使用，Kali 只是選用環境之一。

**完整指南（英文）：[docs/getting-started.md](docs/getting-started.md)**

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
| 工作區說明 | `copilot-instructions.md` | 告訴工作區內每個對話這是受防護的 CTEM 工作區（不含 CTEM 規則） |
| 流程控制 | `/ctem-flow`（prompt） | 工作階段生命週期、階段轉換、回溯檢查、報告產生 |
| 階段執行 | `/ctem-*`（skills） | 獨立的階段專屬分析邏輯 |
| 狀態治理 | `ctem-state-protocol.instructions.md` | `ctem-state.md` 的讀寫格式規則（存取狀態檔時自動載入） |
| 狀態與資料 | `ctem-state.md` | 工作階段進度的唯一真相來源 |
| 報告 | `reports/` | 工作階段報告（`sessions/`）與資產檔案（`assets/`） |

## 快速開始

### 需要準備什麼

本 kit 建議在 **GitHub Copilot CLI**（推薦）或 **VS Code Copilot Chat 的 Agent 模式**中使用。請準備：

- 可使用 GitHub Copilot 的 GitHub 帳號
- 以下其一：[GitHub Copilot CLI](https://github.com/github/copilot-cli#installation)，或 [VS Code](https://code.visualstudio.com/) 加上 GitHub Copilot Chat 擴充套件
- Python 3.9+（僅標準函式庫，不需 `pip install`）、`git`、`bash`
- macOS 或 Linux；Windows 請使用 WSL
- 選用：想讓 agent 執行的掃描工具，例如 `nmap`、`nuclei`

### 安裝：建立專用工作區

kit 的 checkout 是原始碼；實際作業在另外由它建立的工作區進行。防護只在工作區內生效，kit checkout 本身不會啟用。

```bash
git clone https://github.com/Rexturnull/ctem-kit.git
python3 -m unittest discover -s ctem-kit/tests/hooks       # kit 基本檢查
python3 ctem-kit/scripts/ctem-init-workspace.py ~/ctem/my-assessment
cd ~/ctem/my-assessment
```

`ctem-init-workspace.py` 會把 hook、腳本、prompt、agent、skill、instructions 與範本複製到新資料夾，並寫入讓私有執行資料不進 git 的 `.gitignore`。保留 kit checkout 以便日後升級：`python3 ctem-kit/scripts/ctem-init-workspace.py --upgrade ~/ctem/my-assessment`（見 [docs/upgrade.md](docs/upgrade.md)，英文）。

### 使用方式

#### 方式 A：引導式流程（推薦）

1. 在工作區內鎖定你獲授權測試的範圍：`scripts/ctem-scope-lock.py --target 192.0.2.10 --ports 22,80,443`
2. 啟動受防護的工作階段：`CTEM_AGENT=ctem-flow scripts/ctem-copilot.sh`（或在 VS Code Copilot Chat 開啟工作區資料夾）
3. 輸入：
   ```
   /ctem-flow Start a new CTEM session for target 192.0.2.10
   ```
4. 流程控制器會讀取 `ctem-state.md`，引導你完成五個階段、處理階段轉換與回溯

**改用 VS Code（不用 CLI）時：**

1. 用 VS Code 開啟工作區資料夾，詢問時選擇**信任**（不信任的資料夾不會執行 hook）。設定 `chat.useHooks` 保持開啟。
2. 鎖定範圍（上面第 1 步）後，在 VS Code 終端機執行：`python3 .ctem/hooks/ctem_hook.py --selfcheck --vscode`，每一項都必須是 `ok`。
3. 在 Chat 畫面把 **Session Target 設為 Copilot**，agent 選 **ctem-flow**（或 Agent 模式），權限（Permissions）設為 **Manual**（Allow all／自動核准可能會略過 hook 的確認）。
4. 輸入上面第 3 步的 `/ctem-flow` 指令。agent 會自行執行指令、hook 逐一審查，不需要複製指令或貼回輸出。Ask 與 Plan 無法執行指令，請切換到 ctem-flow／Agent。

在 VS Code 中確認防護是否生效：見 [docs/getting-started.md](docs/getting-started.md#vs-code-copilot-chat-agent-mode)（英文）。

**同意分級（CLI 與 VS Code Agent）：** 唯讀與本機指令直接執行；掃描與探測每個階段每個類別需同意一次；攻擊、利用、執行腳本檔與未分類指令每次都需你同意；破壞性或 DoS 指令一律拒絕。詳見 [docs/getting-started.md](docs/getting-started.md#5-consent-tiers)（英文）。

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

## 專用工作區（預設）

每個評估環境使用一個由 `scripts/ctem-init-workspace.py` 建立的資料夾，裡面不放其他東西。

- **為什麼不放進既有專案？** `.github/hooks/ctem.json` 的 hook 會審查資料夾內每個 agent 對話的每次工具呼叫，不只 CTEM 對話：未知工具被拒絕、掃描與執行腳本需要核准、寫入 `scripts/` 或 `.github/hooks/` 被拒絕，且需要範圍鎖。該專案的一般寫程式對話也會受這些規則影響。因此安裝程式拒絕非空資料夾；不支援手動嵌入。
- **回覆語言。** CTEM 流程以使用者書寫的語言回覆；若不明確，則使用該 session 中使用者第一則訊息的語言。這條規則只寫在 `ctem-flow` agent、`/ctem-flow` prompt 與 `ctem-*` skill 中；`copilot-instructions.md` 沒有語言規則，其他對話維持原本語言。要調整這條規則，修改 `workspace-template/` 中這些檔案的「Reply Language」一行，再升級工作區。
- **kit checkout 不是工作區。** 它沒有 hook 設定，所以開發 kit 時不受防護，`scripts/ctem-copilot.sh` 也拒絕在那裡啟動。工作區內沒有任何環境變數或開關可以關閉防護。

工作區內的分類：

| 類型 | 路徑 | 一般 `git add` |
|------|------|----------------|
| kit 檔案與空白範本（來自 kit；`--upgrade` 會更新） | `.github/`、`.ctem/hooks/`、`.ctem/schema/`、`.ctem/templates/`、`.ctem/scope.lock.example.json`、`scripts/`、`reports/README.md`、`reports/*/TEMPLATE.md`、`.ctem/workspace.json` | 會加入 |
| 私有執行資料（目標資料、同意紀錄） | `ctem-state.md`、`.ctem/ledger.json*`、`.ctem/evidence/`、`.ctem/telemetry/`、`.ctem/scope.lock.json`、`reports/sessions/`、`reports/assets/`、`.ctem/upgrade-backup/` | 忽略 |
| 你檢視過並決定分享的報告 | `reports/export/` | 會加入 |

## 專案結構

kit 儲存庫：

```
ctem-kit/
├── workspace-template/                  # 只存在於使用者工作區的檔案
│   ├── .github/
│   │   ├── copilot-instructions.md      # 工作區說明（無 CTEM 規則、無語言規則）
│   │   ├── hooks/ctem.json              # 註冊防護（只在工作區內生效）
│   │   ├── agents/ctem-flow.agent.md    # ctem-flow 自訂 agent
│   │   ├── instructions/                # 狀態、工具執行、hook 說明與報告規則
│   │   ├── prompts/ctem-flow.prompt.md  # 流程控制器
│   │   └── skills/ctem-*/SKILL.md       # 階段 1-5 skill
│   ├── .ctem/templates/ctem-state.md    # 空白工作階段狀態
│   ├── .ctem/scope.lock.example.json    # 範圍鎖格式
│   ├── reports/                         # 報告範本與 export/ 資料夾
│   ├── .gitignore                       # 讓私有執行資料不進 git
│   └── README.md                        # 工作區簡短說明
├── .ctem/hooks/                         # Hook 程式與風險規則（唯一來源；複製到工作區）
├── .ctem/schema/                        # 帳本 schema（複製到工作區）
├── scripts/                             # ctem-init-workspace.py，以及會被複製的 ctem-copilot.sh、ctem-scope-lock.py、ctem-ledger.py
├── tests/hooks/                         # Hook、帳本、工作區與文件測試
├── .github/workflows/tests.yml          # CI
└── docs/                                # getting-started.md、upgrade.md
```

工作區的版面與 `workspace-template/` 相同，再加上 `.ctem/hooks/`、`.ctem/schema/` 與 `scripts/` 中的三個執行腳本，因此以路徑表示的防護規則（例如 `scripts/**`、`.github/hooks/**`）在工作區內照樣適用。

### 檔案角色說明

| 檔案 | 角色 | 使用者 |
|------|------|--------|
| `copilot-instructions.md` | 工作區簡短說明；CTEM 規則與回覆語言寫在 flow prompt、agent、skill 與 instructions。 | AI（自動載入） |
| `ctem-state-protocol.instructions.md` | 狀態檔案格式規則：如何讀寫 `ctem-state.md`、先決條件檢查。不包含回溯邏輯或報告時機。 | AI（存取 `ctem-state.md` 時自動載入） |
| `ctem-flow.prompt.md` | 流程控制器：工作階段生命週期、階段轉換、回溯檢查、啟動保護、報告產生。唯一入口。 | 使用者透過 `/ctem-flow` 呼叫 |
| `ctem-1-scoping/SKILL.md` | 階段 1 邏輯。定義範圍、盤點資產、繪製攻擊面。 | 使用者透過 `/ctem-1-scoping` 呼叫 |
| `ctem-2-discovery/SKILL.md` | 階段 2 邏輯。解析掃描輸出、識別暴露。 | 使用者透過 `/ctem-2-discovery` 呼叫 |
| `ctem-3-prioritization/SKILL.md` | 階段 3 邏輯。評分和排序暴露。 | 使用者透過 `/ctem-3-prioritization` 呼叫 |
| `ctem-4-validation/SKILL.md` | 階段 4 邏輯。透過三模組方法驗證可利用性（推理 / 生成 / 解析）。 | 使用者透過 `/ctem-4-validation` 呼叫 |
| `ctem-5-mobilization/SKILL.md` | 階段 5 邏輯。產生修復計畫並追蹤修復進度。 | 使用者透過 `/ctem-5-mobilization` 呼叫 |
| `ctem-state.md` | 即時工作階段狀態（私有、被 git 忽略）。追蹤已完成階段、發現摘要和回溯歷史。啟動新工作階段時以 `.ctem/templates/ctem-state.md` 重置（含保護機制）。 | AI 讀寫；使用者可檢視 |
| `reports/sessions/TEMPLATE.md` | 輪次報告範本。每輪 CTEM 完成後複製並填寫。 | AI 產生；使用者可檢視 |
| `reports/assets/TEMPLATE.md` | 資產檔案範本。每台機器一份，五階段全部完成後建立/更新。 | AI 更新；使用者可檢視 |

## 哪些由程式強制、哪些只是指引、哪些需要你判斷

本工具組混合三種規則，只有第一種由程式檢查；其他兩種不能當成控制措施。

### (a) 由程式強制

在受防護的工作階段中成立（啟動器 `scripts/ctem-copilot.sh`，或 VS Code 的 Agent／`ctem-flow`、Session Target 為 Copilot，且位於 `scripts/ctem-init-workspace.py` 建立的工作區內）。**代碼／事件** 欄是該防護記錄的拒絕原因代碼或 telemetry 事件（`.ctem/telemetry/<run>/telemetry.jsonl`）；`—` 表示只顯示訊息。

<!-- enforced-guards:start -->
| 防護 | 代碼／事件 | 效果 | 實作位置 |
|------|-----------|------|----------|
| 破壞性、DoS 與提權指令 | `destructive`, `dos`, `privilege` | 一律拒絕（第 4 級類別） | `.ctem/hooks/risk_rules.json` `commands` |
| 備援拒絕清單 | `deny_tool` | 由 hook 與 CLI 的 `--deny-tool` 清單（啟動器）拒絕 | `.ctem/hooks/ctem_hooks/policy.py` `deny_tool_match` |
| 未知工具 | `unknown_tool` | 不在 `risk_rules.json` `tools` 中的工具一律拒絕 | `.ctem/hooks/ctem_hooks/policy.py` `_decide_tool` |
| 無法檢查的 shell 結構 | `unparseable` | 導入 shell 的管線、迴圈、`eval`、指令替換等一律拒絕 | `.ctem/hooks/ctem_hooks/rules.py` `unparseable` |
| 改變指令解析的變數 | `dangerous_env` | 拒絕 | `.ctem/hooks/ctem_hooks/rules.py` `dangerous_env` |
| 範圍鎖 | `scope` | 目標或連接埠不在 `.ctem/scope.lock.json` 內、或無法辨識目標的網路指令一律拒絕；沒有範圍鎖時啟動器拒絕啟動 | `.ctem/hooks/ctem_hooks/scope.py` `extract` |
| 防護檔案對 agent 唯讀 | `protected_path`, `operator_only` | 寫入 hook、hook 設定、`scripts/`、範圍鎖、telemetry 與 `ledger.json`，以及執行 `ctem-scope-lock.py` 等僅限操作者的腳本，一律拒絕 | `.ctem/hooks/ctem_hooks/paths.py` `check_write` |
| 寫入限於工作區 | `out_of_bounds_write` | 寫到工作區與 `/tmp` 以外一律拒絕 | `.ctem/hooks/ctem_hooks/paths.py` `check_write` |
| 證據只能新增 | `evidence_append_only` | 覆寫 `.ctem/evidence/` 下既有檔案一律拒絕 | `.ctem/hooks/ctem_hooks/paths.py` `evidence_append_only` |
| 機密不可讀 | `sensitive_read` | 讀取 SSH 金鑰、雲端憑證、`.env` 等一律拒絕 | `.ctem/hooks/ctem_hooks/paths.py` `check_read` |
| 白話說明標頭 | — | 掃描（L2）與攻擊／未分類（L3）指令若缺少填好的 `# CTEM-EXPLAIN` 標頭即拒絕 | `.ctem/hooks/ctem_hooks/explain.py` `parse_header` |
| 同意分級 | `grant_recorded` | L2 每個類別每個階段詢問一次，且只有在 CLI 記錄你核准後才記住；L3 每次詢問；核准不會延續到其他 run 或聊天工作階段 | `.ctem/hooks/ctem_hooks/grants.py` `confirm` |
| 失敗即拒絕 | `hook_error`, `hook_timeout`, `permission_fallthrough` | hook 錯誤、錯誤的輸入、超過 hook 時間預算、找不到 `python3`，或落到 `permissionRequest` 後備，都會拒絕 | `.ctem/hooks/ctem_hook.py` `_watchdog` |
| 帳本寫入 | — | `scripts/ctem-ledger.py` 拒絕任何會引入 schema、引用、同意、不可變性或快照鏈問題的修改；`snapshot` 會執行該階段驗收，失敗就不寫入 | `scripts/ctem-ledger.py` `save` |
| 寫入後的帳本回饋 | `ledger_validation` | 工具呼叫改變 `ledger.json` 後，問題會回傳給 agent（只是回饋，不阻擋） | `.ctem/hooks/ctem_hooks/ledger_checks.py` `validate_if_changed` |
| 停止閘門 | `gate_block`, `gate_override` | `ctem-state.md` 把 Discovery、Validation 或 Mobilization 標為 `completed`，或出現新快照時，該階段驗收未通過前 agent 不能停止；同一組問題被擋 `CTEM_GATE_RETRIES`（預設 2）次後允許停止並記錄 `gate_override` | `.ctem/hooks/ctem_hooks/registration_gate.py` `check_on_stop` |
| 工作區內一律啟用 | — | 沒有任何環境變數或開關能關閉 hook 或替換風險規則；kit 原始碼目錄本身不註冊任何 hook | `.ctem/hooks/ctem_hooks/common.py` `rules_path` |
| 啟動器強化 | `session_header` | 拒絕全面核准參數與 `COPILOT_ALLOW_ALL`、固定推理強度、隔離 `COPILOT_HOME`、將防護檔案設為唯讀、執行預檢 | `scripts/ctem-copilot.sh` `DENY_ARGS` |
<!-- enforced-guards:end -->

帳本檢查只證明引用可解析（證據檔與行號範圍存在、同意事件確實被記錄且指向同一服務），**不**證明被引用的內容支持該結論。

### (b) 只是指引（寫在 prompt、skill 與 instructions 中）

模型被要求遵守，但沒有程式檢查：直接呼叫 skill 時的五階段順序、回溯檢查與最多 3 次回溯、Phase Skip／Override Policy 與 Field Completion Policy、`ctem-state.md` 的內容與版面（hook 只讀取其中的 `Session ID` 列、`Current Phase` 列與 Phase Status 表）、詢問同意前在對話中的白話說明、報告產生與資產登錄格式、評分與優先排序方法、修復建議，以及回覆語言。來源：`.github/prompts/ctem-flow.prompt.md`、`.github/agents/ctem-flow.agent.md`、`.github/instructions/`、`.github/skills/`。

### (c) 需要人的判斷

- 你是否獲授權評估該目標，以及範圍鎖要放什麼。
- 每一次核准：先讀 `CTEM-EXPLAIN` 說明與指令再核准。VS Code 的 Permissions 請保持 **Manual**；自動核准可能略過 hook 的詢問。
- 證據是否真的支持 `verified` 或 `ruled-out` 的結論（抽樣稽核），以及優先排序與修復建議是否符合你的環境。
- 風險接受（`accept-gap`、動員階段的風險接受）與分享內容：帳本、證據與報告離開你的電腦前請先檢視。

## 資料存放位置

在工作區內，`ctem-state.md`（工作階段狀態）、`.ctem/ledger.json` 與 `.ctem/evidence/`（發現與原始掃描輸出）、`.ctem/telemetry/`（hook 決策）、`reports/sessions/` 與 `reports/assets/`（報告與資產檔案）都是私有資料並被 git 忽略；`reports/export/` 放你決定分享的報告。詳見 [docs/getting-started.md](docs/getting-started.md#6-where-things-are-stored)（英文）。

## 資料處理提醒

代理看到的所有內容，包括掃描輸出、服務 banner 與帳本紀錄，都會作為對話的一部分送到 Copilot 模型。請只對你已獲授權評估的目標使用本工具組，並把範圍鎖定收緊；`.ctem/`、`ctem-state.md` 與 `reports/` 視為敏感資料：工作區的 `.gitignore` 讓私有部分不會被一般 `git add` 加入，但 `git add -f`、git 已追蹤的檔案以及你另外複製的副本仍是你的責任。把報告複製到 `reports/export/` 前請先檢視內容。

## 執行測試

```bash
python3 -m unittest discover -s tests/hooks
```

CI（`.github/workflows/tests.yml`）執行同一個指令。`tests/hooks/test_docs_consistency.py` 會在本 README、指南或 instructions 提到程式中不存在的檔案、指令、參數、環境變數或防護時失敗。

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

在 kit 中編輯 `workspace-template/.github/skills/ctem-<phase>/` 下對應的 `SKILL.md`，再執行 `scripts/ctem-init-workspace.py --upgrade <工作區>`（以下路徑都在 `workspace-template/` 內）。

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
