# CTEM Session State

<!-- 此檔案由 AI 在執行 CTEM 流程時自動維護 -->
<!-- 每個階段結束後更新狀態表和轉換日誌 -->
<!-- ctem-flow 根據此檔案判斷下一步和回溯需求 -->

## Session Info

| Field | Value |
|-------|-------|
| Session ID | *(initialized by coordinator)* |
| Target | *(initialized by coordinator)* |
| Started | *(timestamp)* |
| Current Phase | *(updated after each transition)* |
| Backtrack Count | 0 |
| Max Backtracks | 3 |

## Phase Status

| # | Phase | Status | Key Findings Summary | Last Updated |
|---|-------|--------|----------------------|--------------|
| 1 | Scoping | not_started | — | — |
| 2 | Discovery | not_started | — | — |
| 3 | Prioritization | not_started | — | — |
| 4 | Validation | not_started | — | — |
| 5 | Mobilization | not_started | — | — |

## Phase Summaries

<!-- 每個階段完成後，在此寫入該階段的結構化摘要 -->
<!-- 格式：### <Phase> Summary，內含該階段的關鍵產出 -->
<!-- 下游階段讀取此區塊即可取得前序階段資訊 -->

<!-- Phase summaries will be added here as each phase completes -->

## Observation–Hypothesis Ledger

<!-- 衍生檢視：權威帳本是 .ctem/ledger.json，只能透過 scripts/ctem-ledger.py 寫入 -->
<!-- 此處的表格由 `ctem-ledger.py render-md` 產生，不得手寫、不得當作資料來源 -->
<!-- 規則見 .github/instructions/ctem-state-protocol.instructions.md -->

<!-- 只替換下方兩個標記註解之間的內容；不要改動標記本身，也不要覆蓋整個檔案 -->

<!-- ctem-ledger:begin -->
<!-- (run `python3 scripts/ctem-ledger.py render-md` and place its output here, replacing everything between these two markers) -->
<!-- ctem-ledger:end -->

## Transition Log

<!-- 每次階段轉換（包含回溯）記錄在此 -->
<!-- 格式：FROM → TO | REASON | TIMESTAMP -->

| # | From | To | Type | Reason | Timestamp |
|---|------|----|------|--------|-----------|
| *(empty — entries added during session)* | | | | | |

## Backtrack History

<!-- 僅記錄回溯事件，用於追蹤和限制回溯次數 -->

| # | From Phase | To Phase | Trigger | Reasoning |
|---|------------|----------|---------|-----------|
| *(empty — entries added if backtracking occurs)* | | | | |
