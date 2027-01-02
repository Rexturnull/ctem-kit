# CTEM Kit

CTEM Kit 幫你用 GitHub Copilot 跑完 **Gartner CTEM（持續威脅暴露管理）** 的五個階段。它提供每個階段用的 Copilot skill 與 prompt；在 Copilot CLI 裡還有選用的安全防護：每個指令執行前的檢查、限定可測目標的清單（範圍鎖），以及記錄「看到什麼、推論什麼」的帳本。

用法：下載這個 kit，用它建立一個專用的工作區資料夾，再對你已獲授權評估的目標執行 `/ctem-flow`。一般的 Linux 或 macOS 就能用，不一定要 Kali。

**完整指南（英文）：[docs/getting-started.md](docs/getting-started.md)**

## 什麼是 CTEM？

CTEM（Continuous Threat Exposure Management，持續威脅暴露管理）是 Gartner 提出的五階段流程，用來找出並減少組織可能被攻擊的地方：

1. **範圍界定（Scoping）** — 決定要評估什麼：資產、對業務的重要程度、攻擊面的邊界
2. **發現（Discovery）** — 找出暴露：漏洞、錯誤設定、攻擊面上的缺口
3. **優先排序（Prioritization）** — 依風險排序：好不好被利用 × 對業務的影響 × 實際情境
4. **驗證（Validation）** — 確認暴露是真的、能被利用，並排除誤報
5. **動員（Mobilization）** — 寫出修復計畫、指派工作、追蹤到完成

## 架構：Prompt + Skills + Data

| 層級 | 元件 | 用途 |
|------|------|------|
| 工作區說明 | `copilot-instructions.md` | 告訴工作區內每個對話：這是受防護的 CTEM 工作區（裡面沒有 CTEM 規則） |
| 流程控制 | `/ctem-flow`（prompt） | 管理整個 session：階段切換、回溯檢查、產生報告 |
| 階段執行 | `/ctem-*`（skills） | 每個階段各有一個 skill，負責該階段的分析 |
| 狀態規則 | `ctem-state-protocol.instructions.md` | `ctem-state.md` 的讀寫格式（用到該檔時自動載入） |
| 狀態與資料 | `ctem-state.md` | 記錄 session 進度的唯一來源 |
| 報告 | `reports/` | session 報告（`sessions/`）與資產檔案（`assets/`） |

## 快速開始

### 需要準備什麼

請在 **GitHub Copilot CLI**（推薦）或 **VS Code Copilot Chat 的 Agent 模式**使用。你需要：

- 有 GitHub Copilot 權限的 GitHub 帳號
- 以下其一：[GitHub Copilot CLI](https://github.com/github/copilot-cli#installation)，或 [VS Code](https://code.visualstudio.com/) 加上 GitHub Copilot Chat 擴充套件
- Python 3.9+（只用標準函式庫，不需要 `pip install`）、`git`、`bash`
- macOS 或 Linux；Windows 請用 WSL
- 選用：想讓 agent 執行的掃描工具，例如 `nmap`、`nuclei`

### 安裝：建立專用工作區

下載的 ctem-kit 是工具本身；每次評估請先用它建立一個專用的工作區資料夾，並在那裡作業。安全防護只在工作區內啟動。

```bash
git clone https://github.com/Rexturnull/ctem-kit.git
python3 -m unittest discover -s ctem-kit/tests/hooks       # kit 基本檢查
python3 ctem-kit/scripts/ctem-init-workspace.py ~/ctem/my-assessment
cd ~/ctem/my-assessment
```

`ctem-init-workspace.py` 會把 hook（每個指令執行前的檢查）、腳本、prompt、agent、skill、instructions 和範本複製到新資料夾，並寫入一個 `.gitignore`，讓私人資料不會進 git。請保留 ctem-kit 資料夾，之後要升級工作區時會用到：`python3 ctem-kit/scripts/ctem-init-workspace.py --upgrade ~/ctem/my-assessment`（見 [docs/upgrade.md](docs/upgrade.md)，英文）。

### 使用方式

#### 方式 A：引導式流程（推薦）

1. 在工作區裡，鎖定你獲授權測試的目標：`scripts/ctem-scope-lock.py --target 192.0.2.10 --ports 22,80,443`
2. 啟動受防護的 session：`CTEM_AGENT=ctem-flow scripts/ctem-copilot.sh`（或用 VS Code Copilot Chat 開啟工作區資料夾）
3. 輸入：
   ```
   /ctem-flow Start a new CTEM session for target 192.0.2.10
   ```
4. `/ctem-flow` 會讀取 `ctem-state.md`，帶你走完五個階段，需要時也會建議回到前面的階段。

**改用 VS Code（不用 CLI）：**

1. 用 VS Code 開啟工作區資料夾，出現詢問時選**信任**（不信任的資料夾不會執行 hook）。設定 `chat.useHooks` 要保持開啟。
2. 鎖定範圍（上面第 1 步）後，在 VS Code 終端機執行：`python3 .ctem/hooks/ctem_hook.py --selfcheck --vscode`。每一項都要是 `ok`。
3. 在 Chat 畫面把 **Session Target 設為 Copilot**，agent 選 **ctem-flow**（或 Agent 模式），並把 Permissions 設為 **Manual**。Allow all 和自動核准可能會跳過 hook 的確認。
4. 輸入上面第 3 步的 `/ctem-flow` 指令。agent 會自己執行指令，hook 會逐一檢查，你不用複製指令或貼回輸出。Ask 和 Plan 不能執行指令，請切換到 ctem-flow 或 Agent。

想確認 VS Code 裡的防護有沒有生效，見 [docs/getting-started.md](docs/getting-started.md#vs-code-copilot-chat-agent-mode)（英文）。

**同意分級（CLI 與 VS Code Agent）：**

- 唯讀和本機指令直接執行，不會問你。
- 掃描和探測：每個階段、每個類別核准一次。
- 攻擊、漏洞利用、腳本檔，以及 kit 無法歸類的指令：每次都要你核准。
- 破壞性或 DoS 指令一律拒絕。

詳見 [docs/getting-started.md](docs/getting-started.md#5-consent-tiers)（英文）。

#### 方式 B：單獨執行某個階段

每個階段都能用斜線指令單獨執行：

| 指令 | 階段 | 功能 |
|------|------|------|
| `/ctem-1-scoping` | 1. 範圍界定 | 定義目標範圍、列出資產 |
| `/ctem-2-discovery` | 2. 發現 | 解析工具輸出、找出暴露 |
| `/ctem-3-prioritization` | 3. 優先排序 | 依風險評分與排序 |
| `/ctem-4-validation` | 4. 驗證 | 確認能否利用、排除誤報 |
| `/ctem-5-mobilization` | 5. 動員 | 產生修復計畫與待辦項目 |

> **注意**：一個一個階段單獨跑時，階段順序和 `ctem-state.md` 的更新要你自己管。方式 A 由 `/ctem-flow` 幫你處理。

#### 方式 C：接續上次的 session

如果你中途停下來了：

1. 開啟 Copilot Chat
2. 輸入：
   ```
   /ctem-flow 繼續
   ```
3. `/ctem-flow` 會讀取 `ctem-state.md`，從上次停下的地方繼續

#### 常用指令

| 你想做什麼 | 輸入什麼 |
|-----------|---------|
| 開始新的 session | `/ctem-flow 對 <目標> 啟動新會話` |
| 繼續 | `/ctem-flow 繼續` |
| 某階段完成後 | `/ctem-flow 階段完成，下一步？` |
| 重做某階段 | `/ctem-flow 回到 Validation` |
| 跳過目前的建議 | `/ctem-flow 跳到 Mobilization` |
| 看 session 摘要 | `/ctem-flow 摘要` |

## 專用工作區（預設）

每次評估用一個專用的工作區資料夾，用 `scripts/ctem-init-workspace.py` 建立，裡面不要放其他東西。

- **為什麼不能放進既有專案？** `.github/hooks/ctem.json` 的 hook 會檢查這個資料夾裡每個 agent 對話的每次工具呼叫，不只 CTEM 對話。不認識的工具會被拒絕，掃描和執行腳本要核准，寫入 `scripts/` 或 `.github/hooks/` 會被拒絕，還一定要有範圍鎖。你在該專案裡平常寫程式的對話也會碰到這些規則。所以安裝程式不接受非空資料夾，也不支援手動把 kit 放進專案。
- **回覆語言。** CTEM 會用你寫的語言回覆；不確定時，用你在該 session 第一則訊息的語言。這條規則只寫在 `ctem-flow` agent、`/ctem-flow` prompt 和 `ctem-*` skill 裡。`copilot-instructions.md` 沒有語言規則，所以其他對話照原本的語言回覆。想改的話，修改 `workspace-template/` 裡這些檔案的「Reply Language」那一行，再升級工作區。
- **ctem-kit 資料夾不是工作區。** 它沒有 hook 設定，所以在 kit 本身作業時沒有防護，`scripts/ctem-copilot.sh` 也不會在那裡啟動。在工作區裡，沒有任何環境變數或開關能關掉防護。

工作區裡各類檔案的位置：

| 類型 | 路徑 | 一般 `git add` |
|------|------|----------------|
| kit 檔案與空白範本（來自 kit；`--upgrade` 會更新） | `.github/`、`.ctem/hooks/`、`.ctem/schema/`、`.ctem/templates/`、`.ctem/scope.lock.example.json`、`scripts/`、`reports/README.md`、`reports/*/TEMPLATE.md`、`.ctem/workspace.json` | 會加入 |
| 私人的執行資料（目標資料、同意紀錄） | `ctem-state.md`、`.ctem/ledger.json*`、`.ctem/evidence/`、`.ctem/telemetry/`、`.ctem/scope.lock.json`、`reports/sessions/`、`reports/assets/`、`.ctem/upgrade-backup/` | 忽略 |
| 你檢查過、決定分享的報告 | `reports/export/` | 會加入 |

## 專案結構

kit 儲存庫：

```
ctem-kit/
├── workspace-template/                  # 只會出現在使用者工作區的檔案
│   ├── .github/
│   │   ├── copilot-instructions.md      # 工作區說明（無 CTEM 規則、無語言規則）
│   │   ├── hooks/ctem.json              # 註冊防護（只在工作區內生效）
│   │   ├── agents/ctem-flow.agent.md    # ctem-flow 自訂 agent
│   │   ├── instructions/                # 狀態、工具執行、hook 說明與報告規則
│   │   ├── prompts/ctem-flow.prompt.md  # 流程控制器
│   │   └── skills/ctem-*/SKILL.md       # 階段 1-5 skill
│   ├── .ctem/templates/ctem-state.md    # 空白的 session 狀態
│   ├── .ctem/scope.lock.example.json    # 範圍鎖格式
│   ├── reports/                         # 報告範本與 export/ 資料夾
│   ├── .gitignore                       # 讓私人執行資料不進 git
│   └── README.md                        # 工作區簡短說明
├── .ctem/hooks/                         # Hook 程式與風險規則（唯一來源；會複製到工作區）
├── .ctem/schema/                        # 帳本 schema（會複製到工作區）
├── scripts/                             # ctem-init-workspace.py，以及會被複製的 ctem-copilot.sh、ctem-scope-lock.py、ctem-ledger.py
├── tests/hooks/                         # Hook、帳本、工作區與文件測試
├── .github/workflows/tests.yml          # CI
└── docs/                                # getting-started.md、upgrade.md
```

工作區的結構和 `workspace-template/` 一樣，再加上 `.ctem/hooks/`、`.ctem/schema/`，以及 `scripts/` 裡的三個執行腳本。防護規則用 `scripts/**`、`.github/hooks/**` 這類路徑來寫，所以在工作區裡直接適用。

### 檔案角色說明

| 檔案 | 角色 | 誰會用 |
|------|------|--------|
| `copilot-instructions.md` | 工作區的簡短說明。CTEM 規則和回覆語言寫在 flow prompt、agent、skill 和 instructions 裡。 | AI（自動載入） |
| `ctem-state-protocol.instructions.md` | 狀態檔的格式規則：怎麼讀寫 `ctem-state.md`、要先做哪些檢查。不含回溯邏輯和報告時機。 | AI（用到 `ctem-state.md` 時自動載入） |
| `ctem-flow.prompt.md` | 流程控制器：session 的開始與結束、階段切換、回溯檢查、開始 session 時的保護、產生報告。唯一的入口。 | 你，用 `/ctem-flow` |
| `ctem-1-scoping/SKILL.md` | 階段 1：定義範圍、列出資產、描繪攻擊面。 | 你，用 `/ctem-1-scoping` |
| `ctem-2-discovery/SKILL.md` | 階段 2：解析掃描輸出、找出暴露。 | 你，用 `/ctem-2-discovery` |
| `ctem-3-prioritization/SKILL.md` | 階段 3：評分與排序暴露。 | 你，用 `/ctem-3-prioritization` |
| `ctem-4-validation/SKILL.md` | 階段 4：分三步（推理、生成、解析）確認能否利用。 | 你，用 `/ctem-4-validation` |
| `ctem-5-mobilization/SKILL.md` | 階段 5：產生修復計畫並追蹤修復進度。 | 你，用 `/ctem-5-mobilization` |
| `ctem-state.md` | 即時的 session 狀態（私人，git 會忽略）。記錄已完成的階段、發現摘要和回溯紀錄。開始新 session 時，會用 `.ctem/templates/ctem-state.md` 重設（有保護檢查）。 | AI 讀寫；你可以查看 |
| `reports/sessions/TEMPLATE.md` | session 報告範本。每輪 CTEM 完成後複製並填寫。 | AI 產生；你可以查看 |
| `reports/assets/TEMPLATE.md` | 資產檔案範本。每台機器一份，五個階段都完成後建立或更新。 | AI 更新；你可以查看 |

## 哪些由程式強制、哪些只是指引、哪些需要你判斷

這個 kit 有三種規則，只有第一種由程式檢查。另外兩種不能當成安全控制。

### (a) 由程式強制

下面這些規則是程式真的會擋，不是只靠提醒 AI。就算 AI 想違規，也會被擋下來。

規則要生效，下面兩件事都要做到：

- **用對的方式開啟 AI**：用 `scripts/ctem-copilot.sh` 啟動 Copilot CLI，或在 VS Code 用 Agent 模式／`ctem-flow`（Session Target 選 Copilot）。
- **在工作區資料夾裡**：也就是用 `scripts/ctem-init-workspace.py` 建立的資料夾。

少了任何一個，例如用 Ask 模式或在別的資料夾，這些規則就不會生效。

表格最後一欄「**代碼／事件**」是留給事後查紀錄用的：程式擋下某件事時，會在 `.ctem/telemetry/<run>/telemetry.jsonl` 留下這個代號，之後可以查是哪條規則、為什麼擋。`—` 表示這條規則只在畫面上顯示提示，不另外留紀錄。

<!-- enforced-guards:start -->
| 防護 | 代碼／事件 | 效果 | 實作位置 |
|------|-----------|------|----------|
| 破壞性、DoS 與提權指令 | `destructive`, `dos`, `privilege` | 一律拒絕（第 4 級類別） | `.ctem/hooks/risk_rules.json` `commands` |
| 備援拒絕清單 | `deny_tool` | 由 hook 和 CLI 的 `--deny-tool` 清單（啟動器）拒絕 | `.ctem/hooks/ctem_hooks/policy.py` `deny_tool_match` |
| 不認識的工具 | `unknown_tool` | 不在 `risk_rules.json` `tools` 裡的工具一律拒絕 | `.ctem/hooks/ctem_hooks/policy.py` `_decide_tool` |
| 無法檢查的 shell 寫法 | `unparseable` | 拒絕：導入 shell 的管線、迴圈、`eval`、指令替換等 | `.ctem/hooks/ctem_hooks/rules.py` `unparseable` |
| 會改變指令尋找方式的變數 | `dangerous_env` | 拒絕 | `.ctem/hooks/ctem_hooks/rules.py` `dangerous_env` |
| 範圍鎖 | `scope` | 拒絕：目標或連接埠不在 `.ctem/scope.lock.json` 裡的網路指令，或看不出目標是什麼的網路指令。沒有範圍鎖時，啟動器不會啟動 | `.ctem/hooks/ctem_hooks/scope.py` `extract` |
| 防護檔案對 agent 唯讀 | `protected_path`, `operator_only` | 拒絕：寫入 hook、hook 設定、`scripts/`、範圍鎖、telemetry 和 `ledger.json`，以及執行只有你能執行的腳本，例如 `ctem-scope-lock.py` | `.ctem/hooks/ctem_hooks/paths.py` `check_write` |
| 只能寫在工作區內 | `out_of_bounds_write` | 寫到工作區和 `/tmp` 以外的地方一律拒絕 | `.ctem/hooks/ctem_hooks/paths.py` `check_write` |
| 證據只能新增 | `evidence_append_only` | 覆寫 `.ctem/evidence/` 底下已有的檔案一律拒絕 | `.ctem/hooks/ctem_hooks/paths.py` `evidence_append_only` |
| 機密不能讀 | `sensitive_read` | 讀取 SSH 金鑰、雲端憑證、`.env` 等一律拒絕 | `.ctem/hooks/ctem_hooks/paths.py` `check_read` |
| 白話說明標頭 | — | 掃描（L2）與攻擊／未分類（L3）指令，沒有填好 `# CTEM-EXPLAIN` 標頭就拒絕 | `.ctem/hooks/ctem_hooks/explain.py` `parse_header` |
| 同意分級 | `grant_recorded` | L2 每個類別、每個階段問一次，而且要 CLI 記錄到你核准後才會記住；L3 每次都問；核准不會帶到其他 run 或其他聊天 session | `.ctem/hooks/ctem_hooks/grants.py` `confirm` |
| 出錯就拒絕 | `hook_error`, `hook_timeout`, `permission_fallthrough` | hook 出錯、收到錯誤的輸入、超過時間、找不到 `python3`，或請求走到最後一道 `permissionRequest` 檢查時，一律拒絕 | `.ctem/hooks/ctem_hook.py` `_watchdog` |
| 帳本寫入 | — | `scripts/ctem-ledger.py` 會拒絕任何破壞 schema、引用、同意紀錄、不可修改性或快照鏈的變更；`snapshot` 會先做該階段的驗收，沒過就不寫入 | `scripts/ctem-ledger.py` `save` |
| 寫入後的帳本回饋 | `ledger_validation` | 工具呼叫改了 `ledger.json` 之後，會把問題回報給 agent。這只是回饋，不會擋下 | `.ctem/hooks/ctem_hooks/ledger_checks.py` `validate_if_changed` |
| 停止閘門 | `gate_block`, `gate_override` | `ctem-state.md` 把 Discovery、Validation 或 Mobilization 標為 `completed`，或出現新快照時，該階段驗收沒過，agent 就不能停止。同樣的問題被擋 `CTEM_GATE_RETRIES`（預設 2）次後，agent 可以停止，並記錄 `gate_override` | `.ctem/hooks/ctem_hooks/registration_gate.py` `check_on_stop` |
| 工作區內一律啟用 | — | 沒有任何環境變數或開關能關掉 hook 或換掉風險規則。ctem-kit 資料夾本身不註冊任何 hook | `.ctem/hooks/ctem_hooks/common.py` `rules_path` |
| 啟動器強化 | `session_header` | 拒絕全面核准的參數和 `COPILOT_ALLOW_ALL`、固定推理強度、隔離 `COPILOT_HOME`、把防護檔案設成唯讀，並先做預檢 | `scripts/ctem-copilot.sh` `DENY_ARGS` |
<!-- enforced-guards:end -->

帳本檢查只證明引用找得到：證據檔和行號範圍存在，而且同一個服務確實有同意紀錄。它**不能**證明被引用的內容真的支持結論。

### (b) 只是指引（寫在 prompt、skill 和 instructions 裡）

模型會被要求照做，但沒有程式檢查：

- 直接呼叫 skill 時的五階段順序
- 回溯檢查，以及最多 3 次回溯的上限
- Phase Skip／Override Policy 和 Field Completion Policy
- `ctem-state.md` 的內容和格式（hook 只讀其中的 `Session ID` 列、`Current Phase` 列和 Phase Status 表）
- 詢問同意前，在對話中用白話說明
- 報告怎麼寫、資產登錄怎麼排版
- 評分與優先排序的方法，以及修復建議
- 回覆語言

來源檔：`.github/prompts/ctem-flow.prompt.md`、`.github/agents/ctem-flow.agent.md`、`.github/instructions/`、`.github/skills/`。

### (c) 需要你判斷

- 你有沒有獲授權評估這個目標，以及範圍鎖要放哪些目標。
- 每一次核准：先讀 `CTEM-EXPLAIN` 的說明和指令，再核准。VS Code 的 Permissions 請保持 **Manual**，因為自動核准可能跳過 hook 的詢問。
- 證據是不是真的支持 `verified` 或 `ruled-out` 的結論（抽樣檢查），以及優先順序和修復建議合不合你的環境。
- 接受風險（`accept-gap`，或動員階段的風險接受），以及要分享什麼：帳本、證據和報告離開你的電腦之前，請先看過。

## 資料存放位置

在工作區裡，下面這些是私人資料，git 會忽略：

- `ctem-state.md`（session 狀態）
- `.ctem/ledger.json` 和 `.ctem/evidence/`（發現與原始掃描輸出）
- `.ctem/telemetry/`（hook 的決策紀錄）
- `reports/sessions/` 和 `reports/assets/`（報告與資產檔案）

`reports/export/` 放你決定分享的報告。詳見 [docs/getting-started.md](docs/getting-started.md#6-where-things-are-stored)（英文）。

## 資料處理提醒

agent 看到的所有內容都會送到 Copilot 模型，當作對話的一部分，包括掃描輸出、服務 banner 和帳本紀錄。所以：

- 只對你已獲授權評估的目標使用，並把範圍鎖收緊。
- `.ctem/`、`ctem-state.md` 和 `reports/` 都是敏感資料。工作區的 `.gitignore` 會讓私人部分不被一般的 `git add` 加入，但 `git add -f`、git 已經在追蹤的檔案，以及你另外複製的副本，要你自己負責。
- 把報告複製到 `reports/export/` 之前，請先看過內容。

## 執行測試

```bash
python3 -m unittest discover -s tests/hooks
```

CI（`.github/workflows/tests.yml`）跑的是同一個指令。如果這份 README、指南或 instructions 提到程式裡沒有的檔案、指令、參數、環境變數或防護，`tests/hooks/test_docs_consistency.py` 就會失敗。

## 回溯機制

CTEM 不是一直線走到底。驗證某個暴露時，可能發現新的攻擊面，這時就要回到發現階段。

### 運作方式

- 每個階段結束後，`/ctem-flow` 會做**回溯檢查**。
- 它會把新的發現和 `ctem-state.md` 裡前面階段的結果比對。
- 如果該回頭，它會告訴你回到哪個階段、為什麼。
- 你也可以隨時要求回溯。
- 每個 session 最多回溯 **3 次**，避免無限循環。

### 回溯流程

```
範圍界定 → 發現 → 優先排序 → 驗證 ──→ 動員
                                  │
          ┌───────────────────────┘
          │（驗證時發現新暴露）
          ▼
        發現 → 優先排序 → 驗證 → 動員
```

## 擴充 kit

### 幫階段 skill 補充內容

在 kit 裡修改 `workspace-template/.github/skills/ctem-<phase>/` 底下對應的 `SKILL.md`，再執行 `scripts/ctem-init-workspace.py --upgrade <工作區>`。以下的路徑都在 `workspace-template/` 裡。

### 加入參考資料

在任一個 skill 資料夾裡建立 `references/` 資料夾：

```
.github/skills/ctem-4-validation/
├── SKILL.md
└── references/
    ├── attack-path-reasoning.md
    ├── exploit-validation.md
    └── result-analysis.md
```

在 `SKILL.md` 用相對連結引用：`[攻擊路徑推理](./references/attack-path-reasoning.md)`

### 加入素材／範本

在任一個 skill 資料夾裡建立 `assets/` 資料夾，放可重複使用的範本：

```
.github/skills/ctem-5-mobilization/
├── SKILL.md
└── assets/
    └── remediation-report-template.md
```

## 授權

MIT
