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

Vulnerability discovery must work the way a real attacker works: start from what was actually **observed** on the target, derive **hypotheses** about what that observation could mean, then drive each hypothesis to a resolved **status** through testing. This ledger is the **single source of exploratory tasks** for every phase that performs testing (Discovery, Validation, and in-session Mobilization fix-checks). It is never pre-populated from a static list of "what to check for service X," and no phase may generate an exploratory task that does not trace back to a row in it. Every row traces back to a concrete observation from this session's scan output, manual testing, or user-supplied evidence.

Where useful, frame a hypothesis with a recognized reference vocabulary (MITRE ATT&CK technique IDs, PTES phases). This is optional annotation.

### Source of Truth: `.ctem/ledger.json`

- **`.ctem/ledger.json` is the only authoritative ledger.** Its structure is defined by `.ctem/schema/ledger.schema.json`; read the schema for field names, enums and patterns instead of relying on any prose copy. This document does not restate them.
- The agent writes the ledger **only** through `python3 scripts/ctem-ledger.py <subcommand>`. Never edit `ledger.json` directly (the hooks block direct writes), and never hand-edit the table in `ctem-state.md`.
- The table under `## Observation–Hypothesis Ledger` in `ctem-state.md`, and the copies inside Phase Summaries, are a **derived view** produced by `render-md`. They are never validated, never read back as the source of truth, and never written by hand.
- Run `ctem-ledger.py <subcommand> -h` for exact flags.

| Subcommand | Use |
|------------|-----|
| `init` | Create an empty ledger at session start: `python3 scripts/ctem-ledger.py init --session <new-session-id> --host <target.host> --archive` (L1 command; `--archive` copies any previous ledger to `reports/sessions/<sessionId>.ledger.json` and starts a fresh one; without it, `init` fails if a ledger already exists) |
| `scope` | Add or update a scope inventory entry (canonical service key, in-scope flag, probe state, probe reference) |
| `add` | Add a hypothesis row (always starts `untested`) |
| `update-status` | Move a row to a new status with that status's fields (`--reason`, `--evidence`, `--exposure`, `--independent`); `deferred-accepted` is reachable only through `accept-gap`, and replacement rows only through `supersede` |
| `supersede` | Atomically mark an old row `superseded` and create its replacement with `carriedFrom` (`--id`, `--reason`, `--observation`, `--hypothesis`, `--source-ref`) |
| `accept-gap` | Record a user-approved gap. Order: the command carries a CTEM-EXPLAIN header, the user approves the ask, then the command runs; that approval becomes the row's consent reference |
| `archive` | Optional mid-session backup: copy the ledger to `reports/sessions/<sessionId>.ledger.json`. New sessions do not need it, because `init --archive` archives the previous ledger itself |
| `snapshot --phase <Phase>` | Run that phase's acceptance check and, only if it passes, append a hash-chained snapshot |
| `check` | Validate the ledger and print every problem |
| `render-md` | Print the human-readable table for `ctem-state.md` |

### Method Rules (independent of the file format)

1. **Observation-driven**: a row's `observation` states what was actually seen (a banner, prompt, header, path, error), never a restatement of the service name. The `hypothesis` is a testable claim derived from it. Filler such as "insufficient data" is not an observation; a service with nothing observed is resolved as an accepted gap, not a filler row.
2. **Evidence by reference**: observations cite saved evidence under `.ctem/evidence/` as `<path>#L<start>-<end>`; status-specific evidence goes in `--evidence`. Save the scan output or paste to that directory first, then cite it.
3. **Immutability**: once a row appears in a snapshot, only its status and status-specific fields change. To change what a row says, run `ctem-ledger.py supersede --id <old id> --reason "..." --observation "..." --hypothesis "..." --source-ref "..."`, which atomically marks the old row `superseded` and creates the new row with `carriedFrom` set to the old id. Do not try to do this with separate `add` and `update-status` calls; each half is rejected on its own. Rows are never deleted.
4. **Status meanings** (the set of values is in the schema): `untested` is recorded with no testing; `verified` and `ruled-out` are test outcomes; `inconclusive` means an attempt actually ran and gave no clear answer; `not-executed` means nothing ran because the user declined the command (the helper requires a recorded declined command and links it); `deferred-accepted` means the user knowingly accepted the gap; `superseded` means replaced by newer rows. `inconclusive` and `not-executed` are never interchangeable.
5. **Consent comes from the hooks, not from the agent**: consent references are recorded from hook telemetry. The agent cannot type one in. `deferred-accepted` is reachable only through `accept-gap`, which requires the user's separate, explicit approval for that call. A gap acceptance is its own consent event and is never a default or implied by another consent. `accept-gap` is an L3 command: it needs the `# CTEM-EXPLAIN` header (see `ctem-hook-explain.instructions.md`) and is asked every time. Telemetry is stamped with the Session ID in `ctem-state.md`, so a consent recorded in an earlier run of the same session still resolves after the CLI or chat is restarted; it never resolves for a different session, and it never approves a new command.
6. **Out-of-scope exclusion**: a row for a service marked out of scope, or `unexpected` and not yet user-approved, must not drive an exploratory task in Validation until the user approves that service in scope (`scope --in-scope user-added`).

### Source-Reference Coverage (mechanical metric)

The mechanical check measures **source-reference coverage**: for each in-scope or user-added service in the scope inventory, whether at least one non-filler row exists whose source reference resolves to a real file and line range under `.ctem/evidence/`, or whether the service has an accepted gap. Accepted-gap coverage is reported separately from source-reference coverage and the two are never merged into one number. The scope inventory must include every service Scoping named as in scope, so a service Discovery silently never scanned shows up as a gap.

This metric proves only that references resolve and rows are well-formed. It does **not** prove the cited material supports the claim; that remains a post-hoc human audit of a sample of `verified` and `ruled-out` rows. Do not call this metric "evidence-backed."

### Phase Acceptance (`snapshot --phase`)

A phase may be marked `completed` only after its `snapshot` succeeds. There are exactly three cases; a phase file must cite which one applies:

- **Coverage condition (Discovery)**: acceptance requires source-reference coverage of the scope inventory (including accepted gaps and no filler rows). Rows left `untested` are the normal, expected handoff state; Discovery may complete with all of its rows `untested`.
- **Resolution condition (Validation)**: acceptance requires the Discovery coverage of a non-empty scope inventory, every row resolved with no row left `untested`, and no row tested (`verified`, `ruled-out`, `inconclusive`) on a service marked out of scope or `unexpected`. A run that produced zero exposures is still valid if every row is resolved.
- **No resolution gate (Mobilization)**: Mobilization may append rows during an in-session fix-check and may complete with those rows `untested`; the checks are that a fix-check result does not move a row resolved in the Validation snapshot back to `untested`, and that no row is tested on a service marked out of scope or `unexpected`. It is covered by neither the coverage nor the resolution condition.

Every snapshot also requires all references to resolve (evidence files and line ranges, consent references) and an intact snapshot chain. If a snapshot fails, no snapshot is written; fix the listed problems and retry. Do not set Phase Status to `completed` in `ctem-state.md` before the snapshot succeeds.

Enforcement: `snapshot` and `check` run these checks in code. When Phase Status marks Discovery, Validation or Mobilization `completed` (or a new snapshot appears), the stop hook blocks the end of the turn while the acceptance fails; after `CTEM_GATE_RETRIES` (default 2) blocks for the same problems it lets the turn end and records `gate_override` in telemetry. The rest of `ctem-state.md` (other phases, Phase Summaries, the transition log) is not validated by code.

### Lifecycle

- **Discovery** records each in-scope scope entry with `scope`, then `add`s rows for what was actually observed; derived hypotheses start `untested` unless the scan output already settles one. Unscanned in-scope services are resolved with `accept-gap` only after the user approves.
- **Validation** is the sole consumer of exploratory tasks: every exploratory VTT task cites the Hyp ID that grounds it. Drive every row to a resolved status with `update-status`; a hypothesis that is independently exploitable is promoted to an Exposure ID (`--exposure`, `--independent true`). New observations during testing are new rows.
- **Mobilization** reads the ledger for context and may `add` rows or `update-status` existing ones when a fix-check surfaces something new.
- **Backtrack and re-entry**: any phase that starts or re-enters reads `.ctem/ledger.json` (use `check` and `render-md`), never an older rendered table in a Phase Summary. Rows are never emptied or reset by a backtrack.

### Derived View in `ctem-state.md`

After each ledger write that matters for a handoff, and at each phase completion, run `python3 scripts/ctem-ledger.py render-md` and put its output into `ctem-state.md` **between the `<!-- ctem-ledger:begin -->` and `<!-- ctem-ledger:end -->` marker comments** under `## Observation–Hypothesis Ledger`, replacing only what is between the markers. Use the file edit tool for that replacement; never redirect `render-md` into `ctem-state.md` (`>`), because that overwrites the whole state file. Do not hand-edit the rendered rows. Each Phase Summary's `#### Observation–Hypothesis Ledger` subsection is a render taken when that phase completed and is not updated afterward; later divergence from the live ledger is expected. The authoritative historical record is the hash-chained `snapshots` list in `ledger.json`, not the rendered text.

## State File Format

`ctem-state.md` follows this exact structure (see the template in `ctem-state.md`).
