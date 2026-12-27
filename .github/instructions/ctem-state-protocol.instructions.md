---
description: "CTEM state management protocol. Use when: reading or writing ctem-state.md, tracking phase progress, performing backtrack checks, managing phase transitions."
applyTo: "ctem-state.md"
---

# CTEM State Protocol

This protocol governs how all CTEM skills and prompts interact with `ctem-state.md`.

## Valid Phase Status Values

| Status | Meaning |
|--------|--------|
| `not_started` | Phase has not begun |
| `in_progress` | Phase is currently being executed |
| `completed` | Phase finished with all outputs recorded |
| `skipped` | Phase was bypassed via an explicit user override (see Phase Skip / Override Policy below); it produced no Summary section and its data must be treated as absent, not fabricated |

No other status values are permitted. `skipped` is not a substitute for `completed` — a phase may only become `completed` by actually running and producing its required Summary.

## Prerequisites

A phase's prerequisite is met when all preceding phases have status `completed` **or** `skipped`. Scoping has no prerequisite, and Scoping can never be `skipped` (see below).

## Phase Skip / Override Policy

This section is binding on `ctem-flow.agent.md`, `ctem-flow.prompt.md`, and all five phase skills — none of them may define a different skip/override behavior. It governs what happens when the user issues a `manual-override` request such as "Skip to Mobilization."

**Never skippable — no override can relax this:**
- Scoping must have produced a Scoping Summary with a concrete (non-blank, non-generic-`N/A`) Target Host/Hostname, a Business Criticality rating with its C/I/A ratings, and a non-empty In-Scope Services list, before any other phase may run at all. Every downstream phase's workflow structurally reads these fields to define what it is even assessing; there is no override-suppliable substitute for "what is in scope." If Scoping has not produced this, `/ctem-flow` MUST refuse any skip request and route the user to Scoping, regardless of which phase they asked to skip to.

**What an override MAY relax:**
- The user may bypass one or more intermediate phases' full workflow (e.g., Discovery's scanning, Prioritization's scoring, Validation's testing) and proceed directly to a later phase.
- Each bypassed phase's Phase Status is set to `skipped`. It is never set to `completed` by an override — `completed` means the phase actually ran and wrote its Summary.

**What an override can NEVER relax:**
- It cannot fabricate a skipped phase's Summary data. The phase being entered must treat every field it would otherwise have sourced from a skipped phase using the Field Completion Policy's `N/A (phase skipped by user override, <Session ID>)` form, not an invented or assumed value.
- It cannot waive a receiving phase's own load-bearing data requirements. If a phase cannot structurally proceed without data only a skipped phase would have produced (e.g., Validation has no exposures and no Observation–Hypothesis Ledger rows at all because both Discovery and Prioritization were skipped), the receiving phase MUST invoke Failure Protection (`BLOCKED: ...`) rather than inventing placeholder findings.
- It cannot suppress future Backtrack Checks. The next `/ctem-flow` Decision Flow pass still runs its Backtrack Check against whatever state actually exists and may recommend backtracking to a `skipped` phase if gaps surface (e.g., new assets not in Scoping, or a later phase's own data suggests the skipped phase was actually needed). The original override does not pre-empt this.
- It must be recorded: a `Transition Log` entry with `TYPE: override`, naming every phase being skipped and citing the user's explicit request as the reason.

## Before Starting Any Phase

1. Read `ctem-state.md` from the project root
2. Confirm the current phase and verify that prerequisites are met (see above)
3. If prerequisites are NOT met, STOP and report what is missing
4. Set the phase's status to `in_progress` in the Phase Status table

## After Completing Any Phase

1. Update the Phase Status Table in `ctem-state.md`:
   - Set the completed phase status to `completed`
   - Record timestamp and key findings summary
2. Write (or update) the phase's Summary section under `## Phase Summaries` (see below)
3. Append an entry to the Transition Log
4. Backtrack checks and report generation are managed by `/ctem-flow` — this protocol does not perform them

## Phase Summary Sections

Each phase writes a structured summary into the `## Phase Summaries` area of `ctem-state.md` upon completion. This is the primary mechanism for inter-phase data handoff — downstream phases read these summaries instead of accessing multiple files.

Summary sections must be nested under `## Phase Summaries` and named `### Scoping Summary`, `### Discovery Summary`, `### Prioritization Summary`, `### Validation Summary`, `### Mobilization Summary`.

Each phase skill defines its own summary format. The summary must be concise, structured (use tables where appropriate), and contain only actionable data needed by downstream phases.

When a phase is re-run due to backtracking, its summary section must be **replaced** (not appended) with the updated results.

## Field Completion Policy (N/A Rule)

Every field in every Phase Summary table and every Exposure Registry column must contain either a concrete value or an explicit `N/A (<reason>)`. A blank cell, an empty string, or a bare `—` with no reason is never acceptable.

- Use `N/A (<reason>)` when a field genuinely does not apply to this record — e.g. `CVE: N/A (misconfiguration finding, no CVE assigned)`.
- Do not use `N/A` to avoid doing required work. If a value is missing only because it has not been collected yet, the phase is not complete — go collect it or stop and report what is missing (see Failure Protection in `ctem-flow.prompt.md` / `ctem-flow.agent.md`).
- When auditing completeness (e.g. computing a state-completeness metric), a field written as `N/A (<reason>)` counts as filled; a blank, empty, or bare `—` cell counts as missing.

## Observation–Hypothesis Ledger

Vulnerability discovery must work the way a real attacker works: start from what was actually **observed** on the target, derive **hypotheses** about what that observation could mean, then drive each hypothesis to a resolved **status** through testing. This ledger is the structured, machine-checkable record of that reasoning chain. It is seeded in Discovery and updated in Validation (and, for in-session fix checks, Mobilization) — it is not a fixed per-service checklist, and it must never be pre-populated from a static list of "what to check for service X." Every row must trace back to a concrete observation from this session's scan output or testing.

Where useful, frame the hypothesis using a recognized reference vocabulary (MITRE ATT&CK technique IDs, e.g. `T1078` Valid Accounts, `T1190` Exploit Public-Facing Application; or PTES phases, e.g. Intelligence Gathering, Vulnerability Analysis) so the reasoning is auditable against an external standard rather than invented ad hoc. This is optional annotation, not a requirement to classify every hypothesis.

### Ledger Schema

Write the ledger as a table named `#### Observation–Hypothesis Ledger`, nested under the phase's Summary section (Discovery Summary when first created; Validation Summary carries the updated statuses forward).

| Column | Required | Description |
|--------|----------|-------------|
| # | yes | Row index |
| Service | yes | Affected service/port this observation concerns (must match an entry in Discovery's Open Services Detected table) |
| Observation | yes | The concrete, specific thing that was actually seen — a banner string, an auth prompt, a response header, a config file path, an error message, etc. Never a generic restatement of the service name. |
| Hypothesis | yes | What this observation suggests might be exploitable, phrased as a testable claim (e.g. "the custom handshake may accept a hardcoded credential"), optionally tagged with an ATT&CK technique ID or PTES phase |
| Status | yes | One of: `untested`, `verified`, `ruled-out` |
| Evidence / Reason | required when Status ≠ `untested` | For `verified`: the evidence that confirmed it (command, output reference, or Exposure ID it was promoted to). For `ruled-out`: why it does not hold. For `untested`: may state why testing has not happened yet (e.g. "deferred to Validation") |

### Machine-Checkable Invariants

A hook or reviewer can check the ledger mechanically against these two rules:

1. **Coverage**: every row in the Discovery Summary's `Open Services Detected` table that is `In-Scope = Yes` or `User-added` has **at least one** corresponding Ledger row. A service with zero rows is a coverage gap and must be listed explicitly under a `Scan Coverage Gaps` note before the phase can be marked `completed`, unless the user explicitly accepts the gap (record the one-sentence reason).
2. **Resolution**: every Ledger row has a non-empty Status from the fixed enum, and every row whose Status is `verified` or `ruled-out` has a non-empty Evidence/Reason value (see N/A Rule above — `untested` rows may also carry a reason, but it is not required).

### Lifecycle

- **Discovery** creates the ledger: for each in-scope service actually observed in scan output, record what was seen and derive one or more hypotheses from it. Newly derived hypotheses start at `untested` unless the scan output itself already contains enough evidence to mark one `verified` or `ruled-out` on the spot.
- **Validation** consumes `untested` rows as candidate exploratory tasks in the VTT (in addition to the prioritized exposure list), tests them, and updates Status + Evidence/Reason. A hypothesis that resolves to something independently exploitable is promoted to its own Exposure ID via in-place registration — the ledger row then records that Exposure ID as its evidence.
- **Mobilization** may add rows only when an in-session quick-fix check surfaces a new observation; it otherwise only reads the ledger for context.
- On backtrack, the ledger section is **replaced**, not appended, like other phase summaries.

### Worked Examples (generic — do not copy as a checklist)

These use an invented service name and must not be read as "the things to check for this service type." They illustrate the *reasoning pattern* (observation → hypothesis → status), which must be re-derived from whatever is actually observed on any given target.

| # | Service | Observation | Hypothesis | Status | Evidence / Reason |
|---|---------|-------------|------------|--------|--------------------|
| 1 | TCP/7777 — "AcmeFlow Sync Agent" (invented example service) | Banner returned on connect: `AcmeFlow-Agent/2.1 ready, auth required` with a non-standard challenge-response handshake not matching any documented protocol | Custom/undocumented auth handshakes are a common place for hardcoded or default credentials to survive (T1078 — Valid Accounts; PTES Vulnerability Analysis) | `untested` | Not yet attempted this session — queued for Validation |
| 2 | TCP/7777 — "AcmeFlow Sync Agent" (invented example service) | Unauthenticated `GET /status` on the same service returned internal hostnames and an internal build identifier | Debug/status endpoint left reachable without auth may indicate a broader misconfiguration pattern on this service, and aids further reconnaissance (PTES Intelligence Gathering) | `verified` | Confirmed via direct request in Validation; output showed the same internal hostnames with no auth header sent — promoted to EXP-00X (information-disclosure) |

## State File Format

`ctem-state.md` follows this exact structure (see the template in `ctem-state.md`).
