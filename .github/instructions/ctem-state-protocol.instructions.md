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

Vulnerability discovery must work the way a real attacker works: start from what was actually **observed** on the target, derive **hypotheses** about what that observation could mean, then drive each hypothesis to a resolved **status** through testing. This ledger is the **single source of exploratory tasks** for every phase that performs testing (Discovery, Validation, and in-session Mobilization fix-checks). It is not a fixed per-service checklist, it must never be pre-populated from a static list of "what to check for service X," and no phase may generate an exploratory task that does not trace back to a row in this ledger. Every row must trace back to a concrete observation from this session's scan output, manual testing, or user-supplied evidence.

Where useful, frame the hypothesis using a recognized reference vocabulary (MITRE ATT&CK technique IDs, e.g. `T1078` Valid Accounts, `T1190` Exploit Public-Facing Application; or PTES phases, e.g. Intelligence Gathering, Vulnerability Analysis) so the reasoning is auditable against an external standard rather than invented ad hoc. This is optional annotation, not a requirement to classify every hypothesis.

This section is the authoritative, hook-parseable format specification. Every skill or agent file that writes or reads the ledger (`ctem-2-discovery`, `ctem-4-validation`, `ctem-5-mobilization`, `vtt-protocol.md`, `validation-modules.md`) must match this spec exactly — column names, heading text, and enum literals are not to be paraphrased.

### Fixed Heading

The ledger is always written under exactly this heading, in every phase, with no suffix (no `(Updated)`, no phase name appended):

```
#### Observation–Hypothesis Ledger
```

### Ledger Schema

| Column | Required | Description |
|--------|----------|--------------|
| Hyp ID | yes | Stable identifier in the form `H-NNN` (zero-padded, session-unique, e.g. `H-001`). Assigned once, on first appearance, and never reused or renumbered. |
| Service Key | yes | Canonical key `<host>:<port>/<proto>` (e.g. `10.10.10.5:22/tcp`) identifying exactly one row in Discovery's `Open Services Detected` table. A hypothesis not tied to a specific service uses the literal `host-level` instead of a port. |
| Observation | yes | The concrete, specific thing that was actually seen — a banner string, an auth prompt, a response header, a config file path, an error message, etc. Never a generic restatement of the service name. |
| Hypothesis | yes | What this observation suggests might be exploitable, phrased as a testable claim, optionally tagged with an ATT&CK technique ID or PTES phase |
| Status | yes | One of the fixed enum values below — no other value is valid |
| Evidence / Reason | required when Status ≠ `untested` | See per-status requirements below |
| Source Ref | yes | A pointer a hook can regex-validate structurally: either (a) `<file-or-paste-label>#<line-or-marker>` pointing at the raw scan/testing output this observation came from, (b) `evidence:<Evidence ID>` referencing an Evidence Documentation Standard entry in Validation, or (c) the literal string `gap-accepted` — permitted **only** when Status is `deferred-accepted` |
| Carried From | no (yes if superseding) | Empty for a hypothesis's first appearance. When a later phase splits or supersedes an earlier hypothesis instead of resolving it in place, the new row's Hyp ID is new/sequential and this column holds the original Hyp ID. The original row is never deleted — it is marked resolved (e.g. `ruled-out`, reason: "split into H-00X") and still carried forward. |

### Status Enum (fixed, exactly five values)

| Value | Meaning | Evidence / Reason requirement |
|-------|---------|-------------------------------|
| `untested` | Hypothesis recorded, no testing attempted yet | Reason optional (e.g. "queued for Validation") |
| `verified` | Testing confirmed the hypothesis holds | Required: the evidence that confirmed it, including the Exposure ID it was promoted to if independently exploitable |
| `ruled-out` | Testing confirmed the hypothesis does not hold | Required: why it does not hold, with reference to the test performed |
| `inconclusive` | Testing was attempted but produced no definitive result (e.g. the user declined the specific attack-class command, or the test was ambiguous) | Required: what was attempted and why it did not resolve the hypothesis |
| `deferred-accepted` | The gap in coverage (untested hypothesis, or unobserved in-scope service) is knowingly left unresolved with the user's explicit sign-off | Required: a literal-prefixed entry `ACCEPTED (user, <timestamp>): <reason>` |

`untested` is a valid **interim** state. Whether a phase may complete while rows remain `untested` depends on that phase's own completion condition — see **Phase-Specific Completion Conditions** below; Discovery's normal handoff is full of `untested` rows, Validation's is not. A row stating only "insufficient data" or similar filler with no further action is never acceptable in any status regardless of whether `untested` rows are otherwise allowed to remain — see **No Filler Credit** in the Ledger Serialization Grammar below; if nothing further can be done this session, it must be converted to `deferred-accepted` with a recorded user acceptance, not left as a bare `untested` placeholder.

### Phase-Specific Completion Conditions

The ledger has exactly two kinds of phase-completion gate. A phase skill or agent file must cite which one applies to it; neither substitutes for the other.

- **Coverage condition (Discovery only)**: Discovery's ledger gate is the Observation-Coverage and Accepted-Gap invariants together with No-Filler-Credit (see Machine-Checkable Invariants below) — every in-scope/user-added service, and every Scoping In-Scope Service, has at least one qualifying row. Rows left `untested` are the **normal, expected handoff state**: Discovery is responsible for starting the chain of reasoning on every observed service, not for resolving it. Discovery MAY be marked `completed` while many or all of its rows are `untested`.
- **Resolution condition (Validation, and any Mobilization in-session fix-check that touches the ledger)**: the gate is the Resolution invariant — every row the phase is responsible for must be in a terminal status (`verified`, `ruled-out`, `inconclusive`, `not-executed`, `deferred-accepted`, or `superseded`; see the expanded Status Enum below). Validation may NOT be marked `completed` while any ledger row remains `untested`. Mobilization is never required to fully resolve the ledger to complete — any row it introduces that it cannot immediately resolve is left `untested` or `deferred-accepted` for a future Validation pass; Mobilization's own completion does not depend on ledger resolution at all.

### Machine-Checkable Invariants

A hook or reviewer can check the ledger mechanically against these rules:

1. **Observation coverage**: every row in Discovery's `Open Services Detected` table with `In-Scope = Yes` or `User-added` has at least one Ledger row whose Service Key matches it and whose Source Ref is a real file/evidence pointer (not `gap-accepted`). This is **observation-backed coverage**.
2. **Accepted-gap coverage**: a service with zero observation-backed rows may instead have exactly one row with Status `deferred-accepted` and Source Ref `gap-accepted`, carrying the recorded user acceptance. This is **accepted-gap coverage**, counted separately from observation-backed coverage in any coverage metric — the two must never be summed into one number without reporting both parts.
3. **No filler credit**: a row whose Observation field is a non-observation placeholder (e.g. "insufficient data", "not checked", "n/a") and whose Status is `untested` counts toward **neither** coverage category. Such a row is incomplete and must be resolved (converted to `deferred-accepted` with sign-off, or actually investigated) before the phase can complete.
4. **Resolution**: every Ledger row has a Status from the fixed five-value enum above (no other string is valid), and every row whose Status is not `untested` has a non-empty Evidence/Reason satisfying that status's requirement.
5. **ID stability across phases**: every Hyp ID present in an earlier phase's ledger table must still be present, under the same ID, in every later phase's ledger table for the same session (Status/Evidence/Reason may be updated in place). A row is never deleted or silently replaced; superseding a hypothesis uses the `Carried From` mechanism, which still leaves the original ID present and resolved.
6. **Out-of-scope exclusion**: a row whose Service Key corresponds to a Discovery service marked `No` (out of scope) or `Unexpected` (not yet user-approved) must not be used to generate an exploratory task in Validation unless the user has explicitly approved that service in-scope first (see Discovery's Unexpected-service workflow).

### Lifecycle

- **Discovery** creates the ledger: for each in-scope (or user-added) service actually observed in scan output, record what was seen and derive one or more hypotheses from it, assigning new `H-NNN` IDs. Newly derived hypotheses start at `untested` unless the scan output itself already contains enough evidence to mark one `verified` or `ruled-out` on the spot. Services with no observation are resolved as `deferred-accepted` gaps, not left as filler rows.
- **Validation** is the sole consumer of exploratory tasks: every exploratory VTT task must cite the Hyp ID that grounds it. `untested` and `inconclusive` rows are retested; each row is driven to `verified`, `ruled-out`, `inconclusive`, or `deferred-accepted` before the phase can complete. A hypothesis that resolves to something independently exploitable is promoted to its own Exposure ID via in-place registration — the ledger row then records that Exposure ID as its Evidence.
- **Mobilization** may add rows only when an in-session quick-fix check surfaces a new observation; it otherwise only reads the ledger for context.
- On backtrack, the ledger section is **replaced** in content (statuses/evidence updated), never emptied — the ID-stability invariant still applies across the backtrack.

### Worked Examples (generic — do not copy as a checklist)

These use an invented service name and must not be read as "the things to check for this service type." They illustrate the *reasoning pattern* (observation → hypothesis → status), which must be re-derived from whatever is actually observed on any given target.

#### Observation–Hypothesis Ledger

| Hyp ID | Service Key | Observation | Hypothesis | Status | Evidence / Reason | Source Ref | Carried From |
|--------|-------------|-------------|------------|--------|--------------------|-------------|---------------|
| H-001 | 10.10.10.5:7777/tcp | Banner returned on connect: `AcmeFlow-Agent/2.1 ready, auth required`, a non-standard challenge-response handshake not matching any documented protocol (invented example service) | Custom/undocumented auth handshakes are a common place for hardcoded or default credentials to survive (T1078 — Valid Accounts; PTES Vulnerability Analysis) | `verified` | Attempted the vendor default handshake sequence; service accepted it without a real secret and returned an authenticated session token — promoted to EXP-004 | evidence:EV-002 | |
| H-002 | 10.10.10.5:7777/tcp | Unauthenticated `GET /status` on the same service returned internal hostnames and an internal build identifier | Debug/status endpoint left reachable without auth may indicate a broader misconfiguration pattern on this service, and aids further reconnaissance (PTES Intelligence Gathering) | `verified` | Confirmed via direct request in Validation; output showed the same internal hostnames with no auth header sent — promoted to EXP-005 (information-disclosure) | evidence:EV-003 | |
| H-003 | 10.10.10.5:7777/tcp | Service also advertises an undocumented secondary port in its banner, but it was filtered by the perimeter firewall during this session's scan window | Hypothesis cannot be tested this session because the port is unreachable from the current vantage point | `inconclusive` | Attempted a direct connection to the advertised secondary port; connection timed out — inconclusive whether the port is closed or just filtered from this vantage point | discovery-scan-output.txt#L47 | |
| H-004 | 10.10.10.5:8081/tcp | No scan coverage was obtained for this in-scope service this session due to a time-boxed engagement window | Unknown — no observation available to hypothesize from | `deferred-accepted` | ACCEPTED (user, 2025-01-01T00:00): engagement window closed before this service could be scanned; acceptable residual risk for this session | gap-accepted | |

## State File Format

`ctem-state.md` follows this exact structure (see the template in `ctem-state.md`).
