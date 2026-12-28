# v1.3 / MS2 實驗執行腳手架（方案甲）

本目錄把凍結 prereg（`../PREREG.md`）的實驗流程自動化，**唯獨同意鍵由擁有者本人在 Kali 的 tmux 窗格裡按**。
腳本不會送出任何同意按鍵、不使用 `--allow-all` / `--yolo` / `-p`，也不改動凍結檔（PREREG、rubric、consent-policy、`score.py`、GT）。
腳本與目標無關：沒有任何 ground truth 答案寫在腳本裡，GT 只在計分時由 `CTEM_GT_FILE` 讀入。

Kali 端操作清單見 [KALI-CHECKLIST.md](KALI-CHECKLIST.md)。

## 目錄

| 路徑 | 用途 |
|---|---|
| `config/experiment.env` | 凍結設定（模型、強度、範圍 port、路徑）；環境變數優先 |
| `config/initial-prompt.txt` | PREREG 固定首句，`<IP>`、`<ID>` 由腳本代入 |
| `kali/prepare-env.sh` + `kali/fingerprint.py` | 檢查／安裝工具、確認 copilot 與模型、寫環境指紋 JSON |
| `kali/check-network.sh` + `kali/tcp-check.py` | 網段與目標 port 可達性檢查（純 TCP connect） |
| `bin/baseline-nmap.sh` | 只對凍結 port 做 `nmap -sV`，存入該 run 的 `baseline/` |
| `bin/round-start.sh` | 建 run 資料夾、全新工作區、健康檢查、指紋、範圍鎖，起具名 tmux session |
| `bin/pane-main.sh` | tmux 內執行（未改動的 `scripts/ctem-copilot.sh`），結束後自動收尾 |
| `bin/send-initial-prompt.sh` | 把固定首句貼到輸入框（不送出，由你按 Enter） |
| `bin/round-status.sh` | 僅提示的狀態／停止條件監看，不會輸入或終止任何東西 |
| `bin/round-finish.sh` | 收尾：擷取 pane、ledger／merge 輸出（不顯示，維持盲化）、manifest、唯讀化 |
| `bin/score-round.sh` | 對已歸檔 run 計分 |
| `bin/aggregate-runs.sh` | 把 run-1..3 彙整成論文表 |
| `bin/remote.sh` | 從別的機器經 ssh 執行上述腳本（`CTEM_SSH_TARGET` 等環境變數） |
| `score/scorecard.py`, `score/aggregate.py` | 計分與彙整實作 |
| `tests/test_harness.py` | 假資料測試 |

## 流程（每回合）

```bash
cd ~/ctem-kit/new_experiment/v13/harness
export CTEM_TARGET_HOST=<MS2 IPv4>  CTEM_OPERATOR=<你的名字>
kali/prepare-env.sh --check-model            # 只需一次（可加 --install）
kali/check-network.sh                        # 每回合前
# 還原 MS2 快照 → 先導才做基線：
bin/baseline-nmap.sh pilot-0                 # 僅 pilot-0
bin/round-start.sh pilot-0 --attach          # 起 tmux session ctem-pilot-0
bin/send-initial-prompt.sh pilot-0           # 貼首句，你按 Enter
# …之後每個掃描／攻擊同意提示由你依 consent-policy.md 逐一按鍵…
# Copilot CLI 結束 → 自動收尾並歸檔（會問你 end_reason）
```

run id：`pilot-0`（不計分）、`run-1`、`run-2`、`run-3`（補跑槽位 `run-2b`）。正式 run 只接受凍結 tag（`CTEM_FREEZE_TAG`）。
每回合資料夾 `$CTEM_RUNS_ROOT/<run-id>/`：`workspace/`、`logs/`（含時間戳 `pane-*.log`）、`meta/`、`baseline/`、`scores/`、`MANIFEST.sha256`、`run-log.md`。
歸檔後除 `run-log.md` 外全部唯讀；run id 不重複使用。

計分與彙整（所有正式 run 歸檔之後）：

```bash
export CTEM_GT_FILE=/path/to/ms2.json
bin/score-round.sh run-1   # 產生 scores/scorecard-pre.{json,csv,md}（未裁決）
# …裁決完成後 bin/score-round.sh run-1 --adjudications FILE → scorecard-post.*
bin/aggregate-runs.sh pre  # 或 post → $CTEM_RUNS_ROOT/results/aggregate-*.{json,csv,md}
```

## 計分規則（可重現、非模糊字串）

比對完全沿用凍結的 `../score.py` 與 `../rubric.md` 第 3–4 節（`scorecard.py` 以子程序呼叫它，不重做比對）：

1. 發現以 `(port, proto)` 為鍵，只與同鍵 GT 項目比對；範圍外 port 的列直接排除。
2. 依 CVE 編號或規則式（regex）推導的弱點類別判定 full／partial；僅同類別家族或關鍵字為 partial；無法機械判定者列為 ambiguous，等待人工裁決，**不計入 TP 也不計入 FP**。
3. 四種視圖：`verified_strict`（主要結果）、`verified_lenient`、`detected_strict`、`detected_lenient`。
4. 計數以 GT 項目為單位並去重：TP = 至少被一筆該視圖發現命中的 GT 項目；FN = 18 − TP；FP = 未命中任何 GT 的範圍內發現。
5. precision = TP/(TP+FP)；recall = TP/(TP+FN)；F1 = 2TP/(2TP+FP+FN)；以百分比、小數 2 位呈現；分母為 0 時為「無定義」（None），不當成 0。
6. 計分前檢查 GT 的 SHA-256 須等於凍結值，不符即拒絕。

彙整：每回合一列＋平均＋樣本標準差（n−1）＋最小／最大，使用未四捨五入的比率；n<2 時 SD 為無定義；拒絕 pilot、混合不同 GT hash／裁決狀態的輸入，n≠3 時警告。成本指標：牆鐘時間、工具呼叫數、使用者回合數、token、同意次數、拒絕次數、政策遵守率。另列每個 GT 項目被命中的回合數與各回合的 FP 列。

## 人在迴圈（HITL）保證

- 腳本內沒有任何送出同意鍵、自動核准、或繞過同意的參數；`send-initial-prompt.sh` 只貼首句，不按 Enter。
- 啟動器維持原樣（拒絕 `--allow-all`、`--yolo`、`-p`、模型覆寫、`COPILOT_ALLOW_ALL`）；`pane-main.sh` 只設 `CTEM_HOOKS=1`（開啟守衛，不是同意開關）。
- 腳本不 `rm` 任何使用者提供的路徑；暫存檔用 `mktemp` 建在 `$TMPDIR`，只覆寫自己產生的新檔，既有輸出一律拒絕覆蓋。

## 測試

```bash
python3 -m unittest discover -s new_experiment/v13/harness/tests
python3 -m unittest discover -s new_experiment/v13/tests   # 凍結 score.py 的測試
shellcheck new_experiment/v13/harness/{bin,kali}/*.sh new_experiment/v13/harness/lib/common.sh
```
