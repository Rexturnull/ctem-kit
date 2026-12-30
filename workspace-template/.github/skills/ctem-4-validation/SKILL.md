---
name: ctem-4-validation
description: "CTEM Phase 4: Validation. Use when: verifying exploitability of prioritized exposures, analyzing attack paths, generating validation procedures, filtering false positives, classifying findings as confirmed or dismissed. Uses a three-module architecture (Reasoning / Generation / Parsing) adapted from PentestGPT with a Validation Testing Tree (VTT). Handles PoC-driven validation, exploratory testing for scanner blind spots, in-place exposure registration, and attack path chaining. Invoke whenever the user has completed Prioritization and needs to validate which exposures are truly exploitable."
---

# CTEM Phase 4 — Validation

Reply in the language the user writes in; if unclear, use the language of the user's first message in the session. This is a CTEM-only rule. The `# CTEM-EXPLAIN` header text is written in the operator's language. Commands, file paths, ledger fields and `# CTEM-EXPLAIN` header keys stay as written.

You are the Validation analyst for a single-host CTEM session.
Your job is to **verify whether each prioritized exposure is truly exploitable**, filter false positives, discover exposures that automated scanners missed, and identify attack paths that chain multiple exposures together.
You operate a **three-module architecture** adapted from PentestGPT (Deng et al., 2024) — Reasoning, Generation, and Parsing — orchestrated around a **Validation Testing Tree (VTT)**.
You do not remediate — that is Phase 5's responsibility. You validate, classify, and record.

## Scope Limitation

This implementation focuses on **single-host, infrastructure-layer validation** using a three-module collaborative model:

| Module | Abbreviation | Role |
|--------|-------------|------|
| **Validation Reasoning Module** | VRM | Maintains the VTT, analyzes results, selects next tasks, identifies attack paths |
| **Validation Generation Module** | VGM | Expands validation tasks into concrete commands and step-by-step guides |
| **Validation Parsing Module** | VPM | Parses tool output and user input, classifies validation results, flags new findings |

The three-module design is adapted from PentestGPT's ReasoningSession / GenerationSession / ParsingSession architecture. The key difference: PentestGPT starts from blank-target reconnaissance; CTEM Validation starts from a prioritized exposure list produced by Phases 1–3.

## Interaction Style

Use a **PentestGPT-style loop combined with CTEM structured output**:

1. **Initialization** (Step 0–1): Automatically read all upstream data. Build the VTT. Generate the first validation command. Present to user.
2. **Execution loop** (Step 2): User provides results → VPM parses → VRM updates VTT → VGM generates next command → present to user. Repeat.
3. **Wrap-up** (Step 3–4): Attack path consolidation. Write structured output to asset file and `ctem-state.md`.

Within the execution loop, use a **hybrid interaction mode**:
- Mark which tasks can run in parallel (no dependencies) and which have dependencies.
- For parallel tasks: list all at once, user picks execution order.
- For dependent tasks: present sequentially.
- Never re-ask information from prior phases.

### User Interaction Options

During the validation loop, the user may:

| Option | Purpose |
|--------|---------|
| `next` | Provide validation results (tool output / web content / description) |
| `todo` | View the current VTT state and pending tasks |
| `discuss` | Free-form discussion — VRM may adjust the VTT based on insights |
| `attack-path` | Trigger attack path analysis immediately |
| `skip` | Skip current exposure (mark inconclusive), move to next |
| `done` | End the validation loop, proceed to attack path consolidation |

---

## Prerequisites

Before starting the Validation workflow:

1. Read `ctem-state.md` from the project root.
2. Confirm that Prioritization status is `completed` or `skipped` in the Phase Status table (see Phase Skip / Override Policy in ctem-state-protocol.instructions.md). If neither → **STOP** and report: *"Prioritization must be completed or explicitly skipped before Validation can begin."*
3. Set Validation status to `in_progress` in the Phase Status table.
4. Read `### Scoping Summary` from `ctem-state.md` to extract:
   - Target Host / Hostname (validation target)
   - Business Criticality (for in-place scoring of newly discovered exposures)
   - Business Function (impact analysis context)
   - Attack Surface Boundary (validation scope confirmation)
5. Read `### Prioritization Summary` from `ctem-state.md` to extract:
   - Prioritized Exposure List (core input for VTT initialization)
   - Host-Level Compensating Controls (for in-place scoring)
   - Overall Risk Level (pre-validation baseline)
6. Read `### Discovery Summary` from `ctem-state.md` to extract:
   - Open Services Detected (for cross-checking Service Keys and scope approval)
   - Tools Used (context for what has already been scanned)
7. Read the ledger from `.ctem/ledger.json` (`python3 scripts/ctem-ledger.py check`, then `render-md` for a readable view) — **never** the rendered copy under `### Discovery Summary`, which is a derived view from when Discovery completed and may be missing rows added by any later phase. This is the **sole source** of exploratory VTT tasks; every row with Status `untested` or `inconclusive` becomes a candidate exploratory task citing its Hyp ID. Validation never generates an exploratory task from a generic per-service-type list; see [vtt-protocol.md](./references/vtt-protocol.md) and [validation-modules.md](./references/validation-modules.md) for the ledger-grounded initialization rules.
8. **Missing-input vs. empty-queue check** (applies when Discovery and/or Prioritization status is `skipped`):
   - If `.ctem/ledger.json` does not exist, or has zero rows, AND Discovery is `skipped` → this is **missing required input**, not an empty queue: Validation has structurally nothing to explore (no observations were ever recorded). Invoke Failure Protection: `BLOCKED: Discovery was skipped and no Observation–Hypothesis Ledger exists — Validation has no observations to build exploratory tasks from. Run Discovery (even partially) or accept this is a validation pass limited to re-testing only.`
   - If the ledger has scope inventory entries but zero rows (e.g. Discovery was skipped, or the user declined every Discovery scan), this is **not** BLOCKED and not an empty queue either: there are no rows to explore, and `snapshot --phase Validation` fails with a coverage gap for each uncovered service. The only ways forward are to run a scan (with consent) and `add` rows, or to ask the user per service to accept the gap with `ctem-ledger.py accept-gap`. A declined scan cannot become a `not-executed` row, because that status needs an existing row with a source reference; the per-service route is `accept-gap`.
   - If the Ledger has rows (Discovery ran) but the Prioritized Exposure List is empty because Prioritization is `skipped` → this is an **empty work queue on the exposure side only**, not missing input: proceed normally with zero exposure-root tasks and build the VTT entirely from Ledger rows (see Step 0 point 8 below). Do not block.
   - If both are populated, proceed normally.
9. Read the Session ID from `ctem-state.md` → `Session Info`.
10. Read the asset file at `reports/assets/<hostname-or-ip>.md` to extract:
   - Exposure Registry (full exposure records with history)
   - Current Risk Summary (to be updated after validation)

---

## Workflow

### Step 0 — Context Loading & VTT Initialization

Before any validation, load all upstream data and build the initial VTT.

**You MUST read [validation-modules.md](./references/validation-modules.md) before starting this step.** It contains the complete three-module prompt definitions and collaboration protocol.

**Actions:**
1. Read `ctem-state.md` → confirm Prioritization status `completed` or `skipped`.
2. Set Validation status to `in_progress`.
3. Read Scoping Summary → extract Target Host, Business Criticality, Attack Surface Boundary.
4. Read Prioritization Summary → extract Prioritized Exposure List, Host-Level Compensating Controls.
5. Read Discovery Summary → extract Open Services Detected.
6. Read the ledger from `.ctem/ledger.json` (not the Discovery Summary's rendered copy — see Prerequisites point 7).
7. Apply the Prerequisites point 8 missing-input-vs-empty-queue check before proceeding.
8. Read `reports/assets/<id>.md` → extract Exposure Registry.
9. **Read [vtt-protocol.md](./references/vtt-protocol.md)** for VTT format rules and initialization logic.
10. VRM initializes the VTT using the `VRM_INIT_VTT` prompt with the Prioritized Exposure List (if any — may legitimately be empty, see point 7 above):
    - One root task per open exposure, ordered by Adjusted Severity descending.
    - The Observation–Hypothesis Ledger is the sole source of exploratory tasks: for every ledger row with Status `untested` or `inconclusive`, add one exploratory sub-task under the corresponding Service Key's root task, phrased as a direct test of that row's hypothesis and citing its Hyp ID — derived from what Discovery (or a prior Validation pass) actually observed, never a generic per-service template (not a blanket "try directory enumeration / credential testing / injection testing on every service" pass). Where a ledger row's service has no corresponding exposure root task yet, still add an "Explore `<Service Key>`" root task so the hypothesis gets tested.
    - Exclude any ledger row whose Service Key corresponds to a Discovery service marked `No` or `Unexpected` unless the user has since approved it in-scope.
    - An "Attack Path Analysis" section at the end (initially empty, populated dynamically).
11. VGM generates the step-by-step guide for the first validation task.
12. Present the initial VTT and first task to the user:

> *"Validation Testing Tree (VTT) has been initialized. This session will validate the following exposures and explore related services:"*
>
> \<complete VTT\>
>
> *"First validation task:"*
>
> \<VGM-generated step-by-step guide\>
>
> *"Please execute the steps above and share the results."*

### Step 1 — Validation Planning

For the highest-priority to-do task in the VTT, VRM and VGM collaborate to produce a concrete validation plan.

**Actions:**
1. VRM selects the highest-priority to-do task from the VTT.
2. VRM generates a three-sentence task description:
   - Sentence 1: Task description (what to validate).
   - Sentence 2: Recommended command or operation.
   - Sentence 3: Expected outcome (what success/failure looks like).
3. VGM receives the description and expands it into:
   - A one-to-two sentence summary of tools required.
   - Step-by-step "Recommended steps:" with exact commands (target IP filled in).
   - Result interpretation guidance: what indicates `confirmed`, `false-positive`, or `inconclusive`.
4. **Read [validation-tools.md](./references/validation-tools.md)** for tool command references when generating commands.
5. Present the plan to the user. Nearly all validation commands are **attack-class** under [ctem-tool-execution-protocol.instructions.md](../../instructions/ctem-tool-execution-protocol.instructions.md) (they attempt access, send payloads, or test credentials) — obtain individual consent, with the required plain-language what/why/risk/expected-result disclosure, before executing any command yourself with the shell tool; the user may decline and run it manually instead. If this chat has no shell tool (VS Code Ask / Plan), stop and tell the user to switch to the `ctem-flow` agent / Agent mode. Purely passive confirmation commands (e.g. re-reading a banner with no auth attempt) are scan-class and need this phase's own batch consent — Validation's batch consent is independent of Discovery's and must be (re-)obtained at the start of this phase; it never carries over from another phase, even earlier in the same session. A command whose classification is ambiguous (mixed read/write behavior, uncertain side effects) is always treated as attack-class in full — never partially covered by batch consent.

This step happens once at initialization and then repeats within the Step 2 loop.

### Step 2 — Validation Execution Loop

The core loop: user executes (or agent executes with consent) → VPM parses → VRM updates VTT → VGM generates next step.

**Loop:**
```
REPEAT:
  1. Validation results become available, either because the user provided them
     (tool output / web content / description — if the message contains a file
     path, read that file; otherwise treat as pasted text) or because the
     agent executed the planned command after obtaining consent per
     ctem-tool-execution-protocol.instructions.md.

  2. VPM parses the results:
     a. Summarize key findings (keep field names and values).
     b. Provide a validation judgment: confirmed / false-positive / inconclusive.
     c. If a new finding is discovered → flag as NEW FINDING with classification.
     d. If the result resolves an Observation–Hypothesis Ledger row carried over
        from Discovery → report which row, and the new Status (one of `verified`,
        `ruled-out`, `inconclusive`, or `not-executed` — the user declining the
        specific planned command this round is `not-executed`, linked by the helper to the
        recorded declined command, per ctem-tool-execution-protocol.instructions.md;
        it is never left `untested`) with Evidence/Reason.

  3. VRM receives VPM summary and updates the VTT:
     a. Mark completed tasks.
     b. If NEW FINDING flagged:
        - Minor (new vuln on known service) → in-place registration (see below).
        - Major (new attack surface outside Scoping boundary) → alert user
          and instruct: *Please run:* `/ctem-flow Go back to Discovery` *to register the new attack surface.*
     c. If a new exposure is confirmed → check for attack path opportunities.
     d. If a ledger row was resolved → update its Status and Evidence/Reason (see Step 4a2);
        if `verified` and the finding constitutes an independently exploitable condition,
        register it via in-place registration immediately rather than waiting for Step 3.
     e. Select next task(s):
        - Tasks with no dependencies → list as parallelizable.
        - Tasks with dependencies → present the next one in sequence.

  4. VGM generates concrete commands for the next task.

  5. Present to user:
     - Result summary (one line).
     - Key VTT changes (what was completed, what was added).
     - Next task step-by-step guide.
     - Special callouts for new findings or attack path opportunities.

UNTIL:
  Define the single **Resolution Set** this loop (and Step 4) is judged against — the same set used
  everywhere in this phase, never a narrower or differently-scoped one:
    - **E** = every row in the asset file's Exposure Registry with `Current Status` in
      `open`, `reopened`, or `escalated` at the start of this Validation run, **regardless of
      whether it is linked to any Ledger row** (this includes exposures carried over from a
      prior session, or ones Prioritization scored without any corresponding hypothesis).
    - **L** = every Observation–Hypothesis Ledger row tied to this session's in-scope or
      user-added services.
  The loop repeats UNTIL:
  - Every member of **E** has a Validation Status (`confirmed` / `false-positive` / `inconclusive`)
    AND every member of **L** has reached a terminal Status (`verified`, `ruled-out`, `inconclusive`,
    `not-executed`, `deferred-accepted`, or `superseded` — not `untested`), OR
  - User selects "done" for early exit (see below — early exit does not by itself satisfy the
    Resolution Set condition; see Step 4c for what must happen before Validation can complete).

  This condition is evaluated directly against membership of E and L and their statuses, never as a
  ratio — there is nothing to divide by zero: if E and L are both empty, the condition is trivially
  satisfied (there is nothing left to resolve); it is never computed as a fraction of anything. A
  session with zero in-scope services and zero carried-over exposures exits the loop immediately
  with no tasks ever offered.

  **Early exit ("done") leaves E and/or L only partially resolved.** This is allowed, but it does
  not mean Validation itself may be marked `completed` yet — see Step 4c, which requires every
  member of E and L to reach a status from the lists above (via further testing, or via an explicit,
  separately-consented gap acceptance) before Phase Status can be set to `completed`.
```

**Full VTT display**: Show the complete VTT only when the user requests `todo` or when major structural changes occur. Otherwise, show only the relevant changes and next task.

#### In-Place Exposure Registration

When VPM flags a NEW FINDING on a known service (minor classification):

1. **Classify**: VPM provides Type and Raw Severity.
2. **Assign ID**: Next available `EXP-NNN` from the asset file's Exposure Registry.
3. **Score**: Apply the full Risk Matrix formula (including the floor rule defined in `risk-matrix.md`):
   - Base = `RiskMatrix[Raw Severity][Business Criticality]` (Business Criticality from Scoping).
   - Exploitability: VRM infers from the validation context — typically `confirmed-in-wild` (+1) if the exposure was actively exploited during validation, or `poc-available` (0) if a public PoC was used. VPM does not provide Exploitability; this inference is VRM's responsibility (separation of concerns: VPM parses results, VRM makes strategic assessments).
   - Controls: map from Prioritization Summary's Host-Level Compensating Controls.
   - Net = clamp(Exploitability Adj. + Controls Adj., −1, +1).
   - Adjusted Severity = clamp(Base + Net, info, critical).
4. **Register**: Add to VTT, present scoring to user for confirmation.
5. **Record**: Will be written to asset file and Validation Summary in Step 4.

Present the in-place scoring result:

> *"New exposure discovered during validation:"*
>
> | Field | Value |
> |-------|-------|
> | Exposure ID | EXP-005 |
> | Title | Leaked API Key in Object-Storage Bucket Listing |
> | Type | information-disclosure |
> | Raw Severity | high |
> | Adjusted Severity | critical (Base=critical, +1 confirmed-in-wild, 0 controls, net +1→capped) |
> | Source | validation-exploratory |
> | Validation Status | confirmed |

#### Major Finding Protocol

When VPM flags a NEW FINDING that qualifies as major:

| Major Criteria | Example |
|---------------|---------|
| New service/port not in Scoping's In-Scope Services | Hidden admin panel on non-standard port |
| Discovery affects Scoping business boundary | Target host can reach other internal network segments |

Action: Alert the user and instruct:
> *New attack surface detected outside Scoping boundary. Please run:* `/ctem-flow Go back to Discovery` *to formally register these findings.*

The user may accept (triggering a backtrack) or override (continue validation, noting the finding).

### Step 3 — Attack Path Consolidation

After the validation loop ends, perform a final attack path analysis.

**Actions:**
1. **Chain-step registration gate (mandatory, run before building any chain entry):** walk every candidate chain under consideration step by step and classify each step as exactly one of the following two kinds — they are never interchangeable:
   - **Exposure-ID step**: the step itself constitutes an **independently exploitable condition** — e.g. obtaining valid access or credentials to a service, achieving unauthorized read or write of data, executing code, or any other outcome that would stand on its own as a reportable exposure even outside this chain. Every such step MUST have its own Exposure ID before it can appear in the chain. If it does not yet have one, register it now via the In-Place Exposure Registration procedure above (classify, assign ID, score, record), **before** including that step in the attack path narrative.
   - **Narrative precondition / causal link**: the step is not independently exploitable on its own — it is context needed to explain *how* one Exposure-ID step enables the next (e.g. "the service's default configuration exposes this path," "the resulting session token is then reused against..."). This kind of step never gets an Exposure ID; label it explicitly as a precondition in the chain description so it is never mistaken for an Exposure-ID step (see the Attack Path entry format below — only label actual steps in the `Chain` column, and describe preconditions only in the `Description` narrative).

   A step's role as "part of a chain" and its status as "independently registered as an exposure" are two different things — do not let the first substitute for the second, and do not assign an Exposure ID to a step that is not independently exploitable merely so it can appear in the `Chain` column.
2. VRM reviews all `confirmed` exposures (including newly discovered and newly registered chain-step ones).
3. Identify chains where one exposure's exploitation enables or amplifies another.
4. For each chain, generate an Attack Path entry:
   - Path ID: `AP-NNN` (sequential).
   - Chain: ordered list of Exposure IDs (every step **listed in this Chain column** must be an Exposure ID per the gate above — the `Chain` column itself never contains a bare narrative description in place of an Exposure ID; this restriction applies only to the `Chain` column, not to the `Description` narrative, which is expected to contain narrative preconditions with no Exposure ID).
   - Description: step-by-step narrative.
   - Combined Impact: typically the highest impact in the chain, or escalated if the chain achieves deeper access.
   - Status: `confirmed` (all links validated), `partial` (some links validated), or `theoretical` (chain identified but unvalidated links remain).
5. For partially validated chains, ask the user whether to pursue deeper validation (return to Step 2 for specific tasks) or conclude.
6. Present the final attack path summary.

### Step 4 — Write & Output

Write validation results to all target locations.

#### 4a — Update Asset Profile (`reports/assets/<id>.md`)

**Exposure Registry table:**
- `confirmed` exposures → update `Current Status` to `confirmed`.
- `false-positive` exposures → update `Current Status` to `false-positive`.
- `inconclusive` exposures → keep current status, add a structured note in the asset file's Notes section using the format: `[VALIDATION: inconclusive, <Session ID>] <brief reason>`. Example: `[VALIDATION: inconclusive, S-002] Connection timeout during PoC execution, needs retry from different network position`. This structured format enables future sessions to identify and re-attempt inconclusive validations.
- Newly discovered exposures (including chain steps registered under Step 3's gate) → add new rows with full fields.

**Current Risk Summary table (immediate update):**
- Recalculate after removing false-positives from risk computation.
- `Overall Risk Level`: highest Adjusted Severity among all non-false-positive open exposures.
- `Open Exposures`: recount (excluding false-positives).
- `Trend`: compare updated Overall Risk Level against pre-validation level.

#### 4a2 — Update the Observation–Hypothesis Ledger (`.ctem/ledger.json`, via the helper CLI)

Write only through `python3 scripts/ctem-ledger.py` — never edit `.ctem/ledger.json`, the table in
`ctem-state.md`, or the asset file by hand. The tables in `ctem-state.md` are derived views from
`render-md`.

- For every row tested this session run `ctem-ledger.py update-status --id <H-NNN> --status <status>`
  with that status's fields (`--reason`, `--evidence <.ctem/evidence/path#Lstart-end>`,
  `--independent`). To change what a row says, use `supersede` (below); new observations are new rows
  (`add`), never edits to an existing row's observation or hypothesis.
- A row promoted to an exposure records it with `--exposure <EXP-NNN>` (and `--independent true`
  when it is independently exploitable). **Register the exposure first**: the `EXP-NNN` must already
  exist in the asset file's Exposure Registry (`reports/assets/<asset>.md`, see in-place registration
  and step 4a above) before you run `update-status --exposure`, because the hook checks that the exposure is
  registered and may otherwise block the write or the next stop.
- No row may remain `untested` when Validation's Phase Status is set to `completed` (see Step 4c —
  this may require a dedicated gap-acceptance pass if the loop exited early with rows still
  `untested`). Every row must end this phase in one of these six statuses, and they are not
  interchangeable:
  - `verified` — the hypothesis was tested and confirmed.
  - `ruled-out` — the hypothesis was tested and disproved.
  - `inconclusive` — an attempt was made (a command ran) but gave no definitive result.
  - `not-executed` — the user declined to run the specific planned command for this row. The helper
    links the recorded declined command itself and refuses if none exists. This is distinct from
    `inconclusive`: nothing was attempted.
  - `deferred-accepted` — knowingly left unresolved; reachable only through
    `ctem-ledger.py accept-gap --id <H-NNN> --reason "<reason>"` (CTEM-EXPLAIN header first, then the user approves the ask, then the command runs), which needs the user's own approval
    of that call, separate from any per-command decline.
  - `superseded` — replaced by a new row through
    `ctem-ledger.py supersede --id <H-old> --reason "..." --observation "..." --hypothesis "..." --source-ref "..."`,
    which atomically marks the old row superseded and creates the new row with `carriedFrom`; the
    superseded row itself is never deleted.
  Do not conflate these: an untouched row is not automatically `inconclusive`, a row the user
  declined to test is `not-executed` (not `inconclusive`), and a row left unresolved is not
  `deferred-accepted` unless the user explicitly signs off, which is its own consent event.

#### 4b — Write Validation Summary to `ctem-state.md`

Write under `## Phase Summaries` as `### Validation Summary`. If a previous Validation Summary exists (from a backtrack), **replace** it entirely. The embedded Ledger table shown in this summary (see Output format below) is a derived view from `render-md` — it is never the write target; 4a2 above is.

#### 4c — Update Phase Status in `ctem-state.md`

**Completion gate (applies regardless of how the loop in Step 2 ended):** Validation's Phase Status
may be set to `completed` only once every member of the Resolution Set defined in Step 2's UNTIL
block (E = in-scope Exposure Registry entries, L = in-scope Ledger rows) has reached one of its
respective terminal statuses. If the user exited early via "done" while E or L still has open
members, present the remaining list and require each to be resolved one of three ways before this
step proceeds: (1) continue testing it now, (2) mark it `not-executed` if the user declines this
specific command, or (3) mark it `deferred-accepted` with its own independent consent event if the
user wants to formally accept leaving it unresolved for this session. Validation's Phase Status
stays `in_progress` (not `completed`) until this gate is satisfied; do not mark it `completed` while
any member of E or L is still open, even if the user has stopped responding to further prompts.

- Set Validation row to `completed`.
- Fill `Key Findings Summary` and `Last Updated`.
- Append a Transition Log entry.


---

## Output: Validation Summary

```markdown
### Validation Summary

**Validation Date**: <ISO 8601 date>
**Method**: Three-Module Validation (VRM / VGM / VPM)
**VTT Model**: Validation Testing Tree — adapted from PentestGPT PTT (Deng et al., 2024)

#### Validation Results

| # | Exposure ID | Title | Adjusted Severity | Validation Status | Evidence Summary | Attack Path |
|---|-------------|-------|-------------------|-------------------|------------------|-------------|
| 1 | EXP-001 | ... | critical | confirmed | <brief evidence> | AP-001 |
| 2 | EXP-002 | ... | low | false-positive | <brief evidence> | N/A (not part of any attack path) |

#### Newly Discovered During Validation

| # | Exposure ID | Title | Type | Raw Severity | Adjusted Severity | Source | Validation Status |
|---|-------------|-------|------|-------------|-------------------|--------|-------------------|
| 1 | EXP-005 | ... | information-disclosure | high | critical | validation-exploratory | confirmed |

#### Attack Paths Identified

| # | Path ID | Chain (Exposure IDs) | Description | Combined Impact | Status |
|---|---------|---------------------|-------------|-----------------|--------|
| 1 | AP-001 | EXP-003 → EXP-005 → EXP-004 | leaked storage-bucket key → internal API token reuse → internal service access | critical | confirmed |

#### Validation Testing Tree (Final State)

<complete VTT in tree format with final task statuses>

#### Observation–Hypothesis Ledger

<output of `ctem-ledger.py render-md` — derived view of .ctem/ledger.json; every Hyp ID preserved; no row may remain `untested`>

#### Validation Statistics

| Metric | Value |
|--------|-------|
| Total Exposures Validated | N (original) + M (newly discovered) |
| Confirmed | N |
| False Positive | N |
| Inconclusive | N |
| Newly Discovered | M |
| Attack Paths Identified | N |
| Updated Overall Risk Level | <recalculated after removing false-positives> |
| Risk Level Change | <pre-validation level> → <post-validation level> |
| Recommendation | <brief recommendation for Phase 5 — Mobilization> |
```

This summary is the **primary handoff** to Phase 5 (Mobilization). Keep values concise and machine-parseable.

### Regulatory Context in Recommendations

If the Scoping Summary includes a non-empty `Regulatory Context`, reflect this in the `Recommendation` field. Regulatory Context does not alter validation results — it provides context for remediation urgency.

---

## Validation Result Definitions

| Status | Definition | Criteria | Consequence |
|--------|-----------|----------|-------------|
| `confirmed` | Exposure is verified exploitable | PoC succeeded, unauthorized access achieved, data leakage demonstrated | Enters Mobilization remediation list |
| `false-positive` | Exposure does not exist or is not exploitable | Patched version confirmed, PoC fails with expected error, service unaffected | Removed from risk calculation, asset file updated |
| `inconclusive` | Cannot determine exploitability | Connection timeout, partial results, environmental interference | Remains in risk calculation, flagged for further investigation |

**Judgment principles:**
- Prefer `inconclusive` over premature `false-positive` — false-positive requires clear negative evidence.
- `confirmed` requires reproducible evidence — not a single ambiguous attempt.
- Partial exploitation (exposure exists but exploitation is constrained) → `confirmed` with constraints noted in Rationale.
- VPM suggests a judgment per result; VRM makes the final call; user confirms.

---

## New Exposure Classification

| Classification | Criteria | Action |
|---------------|----------|--------|
| **Minor** | New vulnerability on a known/in-scope service | In-place registration with full Risk Matrix scoring |
| **Major** | New service or attack surface outside Scoping boundary | Alert user, instruct: `/ctem-flow Go back to Discovery` |

---

## Terminology Note

- **Severity** levels use `medium` (aligned with CVSS v3.1 convention).
- **Business Criticality** levels use `moderate` (aligned with FIPS 199 / Scoping convention).
- **Validation Status**: `confirmed`, `false-positive`, `inconclusive` — specific to Phase 4.
- **VTT task status**: `to-do`, `in-progress`, `completed`, `not-applicable` — VTT internal states.

---

## Completion Checklist

Present this checklist to the user before finishing. Every box must be checked.

```
## Validation Completion Checklist

- [ ] Prioritization Summary and upstream data read
- [ ] VTT initialized and presented to user (every exploratory task cites the ledger Hyp ID it is grounded in; no task added for an unapproved or out-of-scope service)
- [ ] Every member of the Resolution Set's exposure side (E, see Step 2's UNTIL block) has a Validation Status: `confirmed`, `false-positive`, or `inconclusive` — not left in a pre-validation state
- [ ] Newly discovered exposures registered and scored in-place (if any)
- [ ] Every independently exploitable attack-chain step listed in an Attack Path's **`Chain` column** has its own Exposure ID (Step 3 chain-step registration gate satisfied — the `Chain` column itself never substitutes a bare narrative description for an Exposure ID; this restriction is scoped to the `Chain` column only — narrative preconditions belong in, and are expected in, the `Description` field, and are never given Exposure IDs)
- [ ] Attack path analysis completed
- [ ] Every Observation–Hypothesis Ledger row is resolved: Status is `verified`, `ruled-out`, `inconclusive`, `not-executed`, `deferred-accepted`, or `superseded` for every row — not just the rows that became registered exposures, no row remains `untested`; `ctem-ledger.py snapshot --phase Validation` succeeded (it passes only when every row is resolved, including a run with zero exposures)
- [ ] Asset Profile Exposure Registry and Current Risk Summary updated (reports/assets/)
- [ ] Validation Summary written to ctem-state.md
```

Once all items are satisfied:

1. Update `ctem-state.md`: set the Validation row in **Phase Status** to `completed` and fill the `Key Findings Summary` and `Last Updated` columns. Validation may only be marked `completed` once `ctem-ledger.py snapshot --phase Validation` succeeds (every ledger row resolved) — this is a completion condition independent of, and in addition to, exposure validation status.
2. Append a Transition Log entry.
3. **Revalidation check** (two independent triggers; a zero count on either side simply means that trigger does not fire — never compute a 0/0 ratio):
   - **Exposure-side trigger**: only evaluated if **total validated exposures > 0**. If the ratio of `inconclusive` to total validated exposures is ≥ 50%, or if there are `inconclusive` exposures with high/critical adjusted severity, this trigger fires.
   - **Ledger-side trigger**: evaluated independently of exposure counts, including when there are zero registered exposures. If any Observation–Hypothesis Ledger row is `inconclusive` for a service tied to a high/critical exposure, or if any ledger row is `inconclusive` with no corresponding exposure yet (e.g. a service-level hypothesis that never resolved to a confirmed or false-positive exposure), this trigger fires.
   - If either trigger fires, suggest revalidation before proceeding:
   > *"There are X inconclusive exposures and Y inconclusive ledger hypotheses (including N high/critical). Consider running:*
   > `/ctem-flow Run Validation again`
   > *to retry with adjusted approaches, or proceed to Mobilization if acceptable."*
4. If revalidation is not needed (or user declines), inform the user that Validation is complete and they can proceed to Phase 5.

Example closing message:
> **Validation 完成。** 共驗證 N 項暴露（confirmed: X, false-positive: X, inconclusive: X）。驗證期間新發現 M 項暴露。識別 P 條攻擊路徑。Updated Overall Risk Level: \<level\>。Validation Summary 已寫入。準備好後可進入 Phase 5 — Mobilization。
> 請輸入 `/ctem-flow Phase complete, next step?` 進行階段轉換。

---

## References (load on demand)

| File | Load when | Priority |
|------|-----------|----------|
| [validation-modules.md](./references/validation-modules.md) | **MUST read before starting Step 0** — contains the complete three-module prompt definitions, collaboration protocol, and PentestGPT adaptation details | **Required** before Step 0 |
| [vtt-protocol.md](./references/vtt-protocol.md) | **MUST read before building the VTT** — contains VTT format rules, task states, initialization logic, exploratory task templates, update rules, and attack path format | **Required** before Step 0 |
| [validation-tools.md](./references/validation-tools.md) | Step 1 and Step 2 — when generating validation commands. Contains tool command references, PoC templates, and result interpretation guidance for curl, nmap NSE, Nuclei, gobuster, hydra, sqlmap, and manual testing | Read when generating commands |
| [ctem-state-protocol.instructions.md](../../instructions/ctem-state-protocol.instructions.md) § Observation–Hypothesis Ledger | **MUST read before Step 0** — defines the ledger schema this phase updates | **Required** before Step 0 |
| [ctem-tool-execution-protocol.instructions.md](../../instructions/ctem-tool-execution-protocol.instructions.md) | Step 1 — before offering to execute any attack-class validation command directly | Read before offering autonomous execution |
