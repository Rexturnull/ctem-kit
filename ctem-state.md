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

<!-- 唯一的權威版本：每個階段都讀寫此區塊，不得只讀取某階段 Summary 內嵌的快照 -->
<!-- 格式與規則見 .github/instructions/ctem-state-protocol.instructions.md -->

### Observation–Hypothesis Ledger

| Hyp ID | Service Key | Observation | Hypothesis | Status | Evidence / Reason | Source Ref | Carried From |
|--------|-------------|-------------|------------|--------|--------------------|-------------|---------------|
| *(empty — rows added starting in Discovery)* | | | | | | | |

## Evidence Index

<!-- 每筆被引用的證據一列；Source Ref 以 evidence:EV-NNN 指向此表 -->

| EV-ID | Phase | Recorded By | Pointer | Recorded At |
|-------|-------|-------------|---------|--------------|
| *(empty — rows added as evidence is captured)* | | | | |

## Session Evidence Files

<!-- 僅當證據是貼上的文字而非已存檔案時才需要此表；Source Ref 以 scan:<label>#L<n> 指向此表 -->

| Label | Captured At | Captured In Phase |
|-------|-------------|--------------------|
| *(empty — rows added when pasted evidence is received)* | | |

## Consent & Acceptance Log

<!-- 每筆同意、拒絕或缺口接受事件一列；ledger 的 not-executed / deferred-accepted 以 event: CE-NNN 引用此表 -->

| Event ID | Type | Phase | Timestamp | Actor | Description |
|----------|------|-------|-----------|-------|--------------|
| *(empty — rows added as consent/acceptance events occur)* | | | | | |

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
