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
| Source Ref | yes | A pointer a hook can mechanically resolve: see the **Source Ref Grammar** below — it must be one of `evidence:<EV-ID>`, `scan:<label>#L<n>[-L<m>]`, or the literal `gap-accepted` (only when Status is `deferred-accepted`). The old free-form `<file-or-paste-label>#<line-or-marker>` placeholder is replaced by this grammar. |
| Carried From | no (yes if superseding) | Empty for a hypothesis's first appearance — this blank is a structural absence, not a missing value, and is a permitted exception to the N/A Rule (see Ledger-Specific Blank-Field Exceptions). When a later phase needs to change what an earlier row said (not just its Status), the new row's Hyp ID is new/sequential and this column holds the original Hyp ID. The original row is never deleted — its Status becomes `superseded` and it is still carried forward. See **Row Immutability** below for exactly which edits require a new row versus an in-place update. |

### Evidence Index, Session Evidence Files & Consent Log

Three fixed top-level `ctem-state.md` sections back the Source Ref grammar below. They are single, running, append-only tables shared by every phase — never duplicated per-phase, never reset except at session archive (see `ctem-report-guide.instructions.md`).

**`## Evidence Index`** — one row per piece of saved evidence any phase wants to cite by ID:

| Column | Format |
|--------|--------|
| EV-ID | `EV-NNN`, zero-padded, session-unique, assigned sequentially, never reused |
| Phase | which phase recorded this evidence |
| Recorded By | `Hyp ID` or `Exposure ID` this evidence was originally captured for |
| Pointer | a file path relative to the repo root, optionally with `#L<n>` or `#L<n>-L<m>`; or `paste:<label>` where `<label>` matches a `## Session Evidence Files` row |
| Recorded At | ISO 8601 timestamp |

**`## Session Evidence Files`** — only needed when evidence is pasted text rather than a saved file:

| Column | Format |
|--------|--------|
| Label | short, unique, kebab-case identifier assigned when the paste is first received (e.g. `discovery-scan-1`) |
| Captured At | ISO 8601 timestamp |
| Captured In Phase | which phase received this paste |

**`## Consent & Acceptance Log`** — one row per consent grant, decline, or gap acceptance, so `not-executed` and `deferred-accepted` ledger rows have something concrete to cite:

| Column | Format |
|--------|--------|
| Event ID | `CE-NNN`, zero-padded, session-unique, never reused |
| Type | one of `batch-consent`, `individual-consent`, `consent-declined`, `gap-accepted` |
| Phase | which phase this event occurred in |
| Timestamp | ISO 8601 |
| Actor | `user` or `agent` (who made the decision) |
| Description | one sentence: what was consented to, declined, or accepted as a gap |

This log is the single mechanism referenced by `ctem-tool-execution-protocol.instructions.md`'s Execution & Evidence Logging section and by the ledger's `not-executed`/`deferred-accepted` Evidence/Reason formats — it is not a separate parallel logging system.

### Source Ref Grammar

A Source Ref is exactly one of the following three forms; no other string is valid:

1. `evidence:EV-NNN` — MUST resolve to an existing row in `## Evidence Index` with that exact EV-ID.
2. `scan:<label>#L<n>` or `scan:<label>#L<n>-L<m>` — `<label>` MUST resolve to an existing row in `## Session Evidence Files`, or to a file path already cited by an Evidence Index row in this session. `L<n>` (and the optional `L<m>` range end) is a 1-based line number into that artifact.
3. `gap-accepted` — valid **only** when Status is `deferred-accepted`.

A hook MUST reject any Source Ref that does not match one of these three forms, and MUST further reject forms (1) and (2) if the ID/label they reference does not exist in the corresponding registry table — this is the **reference-resolvable** check (see Mechanical vs. Semantic Checks in the Ledger Serialization Grammar below).

### Status Enum (fixed, exactly seven values)

| Value | Meaning | Evidence / Reason requirement |
|-------|---------|-------------------------------|
| `untested` | Hypothesis recorded, no testing attempted yet | Optional free text (e.g. "queued for Validation") |
| `verified` | Testing confirmed the hypothesis holds | Required: the evidence that confirmed it, including the Exposure ID it was promoted to if independently exploitable |
| `ruled-out` | Testing confirmed the hypothesis does not hold | Required: why it does not hold, with reference to the test performed |
| `inconclusive` | An attempt actually ran (a command was executed, or data was gathered) but produced no definitive result — e.g. timeout, ambiguous output, environmental interference. Never used for a test that was never attempted. | Required: what was attempted and why it did not resolve the hypothesis |
| `not-executed` | No attempt ran because the user declined the proposed command, or consent was withdrawn before execution. Distinct from `inconclusive`: here nothing was actually tried against the target. | Required: literal-prefixed entry `DECLINED (user, <timestamp>): <what was proposed and why it was not run> (event: <CE-ID>)`, where `<CE-ID>` references a `consent-declined` row in the Consent & Acceptance Log (see below) |
| `deferred-accepted` | The gap in coverage (untested hypothesis, or unobserved in-scope service) is knowingly left unresolved with the user's explicit sign-off | Required: literal-prefixed entry `ACCEPTED (user, <timestamp>): <reason> (event: <CE-ID>)`, where `<CE-ID>` references a `gap-accepted` row in the Consent & Acceptance Log (see below) |
| `superseded` | This row's Service Key, Observation, Hypothesis, or Source Ref needed to change rather than just its Status — see Row Immutability below. The row is replaced, not deleted. | Required: literal-prefixed entry `superseded by <Hyp ID>[, <Hyp ID>...]` optionally followed by a short reason |

`inconclusive` and `not-executed` must never be conflated: `inconclusive` means the test ran and gave no clear answer; `not-executed` means the test never ran because the user (not the environment) declined it. A row the user declined to test is `not-executed`, not `inconclusive` — and it is not `deferred-accepted` either unless the user separately signed off on leaving the whole hypothesis unresolved going forward.

### Row Immutability

Once a Hyp ID is assigned, its **Service Key, Observation, Hypothesis, and Source Ref are fixed for that ID's entire lifetime** across every phase's ledger table for the session. Only **Status** and **Evidence / Reason** may ever be updated in place for an existing ID — that is how a row progresses toward resolution.

If a later phase needs to correct, re-frame, or split what an earlier row said — a different observation detail, a different Source Ref, splitting one hypothesis into several more specific ones — it may NOT edit those four fields in place. It must instead:
1. Add one or more new rows with new, sequential Hyp IDs, each with `Carried From` set to the original Hyp ID.
2. Set the original row's Status to `superseded`, with Evidence/Reason naming the new ID(s), e.g. `superseded by H-012, H-013`.

The original row is never deleted and its ID is never reused — this is what makes the ID-stability invariant (below) enforceable by simple set-inclusion rather than requiring semantic diffing of row content.

`untested` is a valid **interim** state. Whether a phase may complete while rows remain `untested` depends on that phase's own completion condition — see **Phase-Specific Completion Conditions** below; Discovery's normal handoff is full of `untested` rows, Validation's is not. A row stating only "insufficient data" or similar filler with no further action is never acceptable in any status regardless of whether `untested` rows are otherwise allowed to remain — see **No Filler Credit** in the Ledger Serialization Grammar below; if nothing further can be done this session, it must be converted to `deferred-accepted` with a recorded user acceptance, not left as a bare `untested` placeholder.

### Phase-Specific Completion Conditions

The ledger has exactly two kinds of phase-completion gate. A phase skill or agent file must cite which one applies to it; neither substitutes for the other.

- **Coverage condition (Discovery only)**: Discovery's ledger gate is the Observation-Coverage and Accepted-Gap invariants together with No-Filler-Credit (see Machine-Checkable Invariants below) — every in-scope/user-added service, and every Scoping In-Scope Service, has at least one qualifying row. Rows left `untested` are the **normal, expected handoff state**: Discovery is responsible for starting the chain of reasoning on every observed service, not for resolving it. Discovery MAY be marked `completed` while many or all of its rows are `untested`.
- **Resolution condition (Validation only)**: the gate is the Resolution invariant — every row Validation is responsible for must be in a terminal status (`verified`, `ruled-out`, `inconclusive`, `not-executed`, `deferred-accepted`, or `superseded`; see the expanded Status Enum below). Validation may NOT be marked `completed` while any ledger row remains `untested`.
- **No gate at all (Mobilization)**: Mobilization's in-session fix-check may append new ledger rows (see Lifecycle below), but this append action is never subject to either gate above, and Mobilization's own Phase Status may become `completed` regardless of what status those appended rows are in — including `untested`. A row Mobilization appends and cannot immediately resolve is simply left `untested` for a future Validation pass; it is only marked `deferred-accepted` if the user takes the separate, explicit action of accepting it as a gap for this session (its own consent event, never a default). Do not read "Mobilization's completion doesn't depend on ledger resolution" as meaning Mobilization is covered by a looser version of the Resolution condition — it is covered by neither condition.

### Machine-Checkable Invariants

A hook or reviewer can check the ledger mechanically against these rules:

1. **Observation coverage**: every row in Discovery's `Open Services Detected` table with `In-Scope = Yes` or `User-added` has at least one Ledger row whose Service Key matches it and whose Source Ref is a real, resolvable `evidence:` or `scan:` pointer (not `gap-accepted`). This is **observation-backed coverage**. The denominator is not Discovery's self-reported table alone: every entry in Scoping Summary's `In-Scope Services` list must also appear somewhere in Discovery's `Open Services Detected` table (as found-open, found-closed/filtered, or explicitly `not-probed` (Discovery's Port State column)) — a service that Scoping named as in-scope but that never appears in Discovery's table at all is itself a coverage gap and requires its own `deferred-accepted` row explaining why no scan ever reached it. This cross-check against an independently-authored list (Scoping's) is what catches a service Discovery silently never scanned, which Discovery's own table cannot catch by itself.
2. **Accepted-gap coverage**: a service with zero observation-backed rows may instead have exactly one row with Status `deferred-accepted` and Source Ref `gap-accepted`, carrying the recorded user acceptance (with its Consent & Acceptance Log event reference). This is **accepted-gap coverage**, counted separately from observation-backed coverage in any coverage metric — the two must never be summed into one number without reporting both parts.
3. **No filler credit (applies regardless of Status)**: a row whose Observation (or, where relevant, Evidence/Reason) is a non-observational placeholder — matching a filler-phrase blocklist such as "insufficient data", "not checked", "n/a", "tbd", "nothing to report", or a bare restatement of the Service Key with no further detail — counts toward **neither** coverage category and is not acceptable evidence for `verified`, `ruled-out`, or `inconclusive` either, no matter what Status is written. This is a correction from an earlier draft of this spec that excluded only the `untested` case; filler text does not become legitimate just because a plausible-looking Status, ID, or Source Ref was attached to it (see the invalid example in the Ledger Serialization Grammar below). Such a row must be rewritten with the actual, even minimal, observation, or converted to `deferred-accepted`. The blocklist is necessarily incomplete — see **Mechanical vs. Semantic Checks** below for what this invariant can and cannot catch by itself.
4. **Resolution**: every Ledger row has a Status from the fixed seven-value enum above (no other string is valid), and every row whose Status is not `untested` has a non-empty Evidence/Reason satisfying that status's requirement (see Status Enum and Row Immutability above for the `superseded`/`not-executed`/`deferred-accepted` literal-prefix formats).
5. **ID stability across phases**: every Hyp ID present in an earlier phase's ledger table must still be present, under the same ID, in every later phase's ledger table for the same session. Per Row Immutability above, only Status/Evidence-Reason may be updated in place for that ID — Service Key, Observation, Hypothesis, and Source Ref never change for an existing ID. A row is never deleted or silently replaced; changing what a row says requires a new ID plus `Carried From`, with the original marked `superseded`.
6. **Out-of-scope exclusion**: a row whose Service Key corresponds to a Discovery service marked `No` (out of scope) or `Unexpected` (not yet user-approved) must not be used to generate an exploratory task in Validation unless the user has explicitly approved that service in-scope first (see Discovery's Unexpected-service workflow).

### Ledger-Specific Blank-Field Exceptions (carve-out from the Field Completion Policy)

The Field Completion Policy (N/A Rule) above requires a concrete value or `N/A (<reason>)` in every field. Exactly two ledger cells are exempt, because for them a blank is a structural fact rather than a missing value, and writing `N/A (...)` there would break the Source Ref / Carried From grammar for a hook:

- **Carried From** — blank is normal and expected for any row that is not itself superseding an earlier one (the common case). The column's grammar is "either a valid Hyp ID, or empty" — not "either a Hyp ID, empty, or the literal string N/A plus free text."
- **Evidence / Reason** — blank is permitted only when Status is `untested` and nothing yet needs to be said; this is Discovery's normal handoff case. The moment Status becomes anything else, Evidence/Reason is mandatory in the literal format that status requires (see Status Enum) — a generic `N/A (<reason>)` does not substitute for the status-specific required format.

No other ledger column may ever be blank. Hyp ID, Service Key, Observation, Hypothesis, Status, and Source Ref must always contain a concrete value; none of them has a legitimate reason to be `N/A` once a row exists at all.

### Ledger Serialization Grammar (authoritative; hook-parseable)

This grammar is binding on every file that writes or reads a ledger table. It exists so that two independent implementations (e.g. two different hook authors, or a hook author and a skill author) parse and validate the same table the same way without guessing.

**Table shape**: a standard GitHub-Flavored-Markdown pipe table — one header row, one separator row, then one data row per ledger entry, always in the fixed 8-column order: `Hyp ID | Service Key | Observation | Hypothesis | Status | Evidence / Reason | Source Ref | Carried From`.

**Cell escaping and whitespace**:
- A cell MUST NOT contain a literal newline. Content that would naturally span multiple lines (e.g. a multi-line evidence excerpt) must be flattened into one line using `; ` as an internal separator, or replaced with a Source Ref pointing at the full multi-line content in a file.
- A literal `|` that is semantically part of a cell's content MUST be written escaped as `\|`. A parser MUST split a row on an unescaped `|` only — e.g. the Python pattern `re.split(r'(?<!\\)\|', line)` — and then un-escape `\|` back to `|` in the resulting cell text.
- Leading and trailing whitespace in a cell is insignificant and MUST be trimmed by the parser before interpretation; authors should not rely on it for anything.
- No cell may be blank except as listed in Ledger-Specific Blank-Field Exceptions above; any other blank or whitespace-only cell is a shape violation.

**Status literal rule**: in the table cell itself, Status is written as the bare lowercase enum word with no Markdown formatting at all — no backticks, no bold, no italics (e.g. write `verified`, never `` `verified` ``). Backticks are used when the enum values are discussed in prose elsewhere in this document and in skill files, but never inside the actual table cell — a hook matching cell content against the enum literal must not have to strip Markdown formatting first.

**Canonical Service Key casing (including IPv6)**:
- General form: `<host>:<port>/<proto>`, or the literal `host-level`.
- `<host>` — IPv4 in dotted-decimal with no leading zeros in any octet; a hostname is lowercase as resolved; an IPv6 address is wrapped in square brackets and normalized per RFC 5952 (lowercase hex digits, no leading zeros within a group, the single longest run of consecutive all-zero groups compressed with `::`), e.g. `[2001:db8::1]`.
- `<port>` — decimal, no leading zeros, 1–65535.
- `<proto>` — lowercase, e.g. `tcp`, `udp`, `icmp`. Any table elsewhere in the state file that displays a protocol in a different case for human readability (e.g. Discovery's `Open Services Detected` table) does not change this: the Service Key itself is always canonicalized to lowercase regardless of how a source table displays it.

**EBNF**:

```ebnf
ledger_table     = header_row , sep_row , { data_row } ;
header_row       = "| Hyp ID | Service Key | Observation | Hypothesis | Status | Evidence / Reason | Source Ref | Carried From |" ;
sep_row          = "|" , 8 * ( "-"+ , "|" ) ;
data_row         = "|" , ws , hyp_id , ws , "|" , ws , service_key , ws , "|" ,
                    ws , cell , ws , "|" , ws , cell , ws , "|" ,
                    ws , status , ws , "|" , ws , cell , ws , "|" ,
                    ws , source_ref , ws , "|" , ws , carried_from , ws , "|" ;
ws               = { " " } ;
cell             = { pipe_escaped | plain_char } ;             (* no literal newline permitted *)
pipe_escaped     = "\|" ;
plain_char       = ? any character except "|" and newline ? ;
hyp_id           = "H-" , digit , digit , digit , { digit } ;
service_key      = "host-level" | ( host , ":" , port , "/" , proto ) ;
host             = ipv4 | ipv6_bracketed | hostname ;
ipv4             = octet , "." , octet , "." , octet , "." , octet ;
octet            = ? 0-255, no leading zeros ? ;
ipv6_bracketed   = "[" , ? RFC 5952 canonical lowercase IPv6 ? , "]" ;
hostname         = lower_alnum , { lower_alnum | "-" | "." } ;
port             = digit , { digit } ;                          (* 1-65535, no leading zeros *)
proto            = lower_alpha , { lower_alpha } ;
status           = "untested" | "verified" | "ruled-out" | "inconclusive"
                  | "not-executed" | "deferred-accepted" | "superseded" ;
source_ref       = ( "evidence:" , ev_id ) | ( "scan:" , label , "#L" , digit , { digit } , [ "-L" , digit , { digit } ] ) | "gap-accepted" ;
ev_id            = "EV-" , digit , digit , digit , { digit } ;
label            = lower_alnum , { lower_alnum | "-" } ;
carried_from     = "" | hyp_id ;
digit            = "0" | "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8" | "9" ;
lower_alpha      = "a" | "b" | ... | "z" ;
lower_alnum      = lower_alpha | digit ;
```

**Mechanical vs. Semantic Checks** — a hook or reviewer can only mechanically verify the following, and must not claim to verify more:

- **Shape valid** (mechanical): the row has exactly 8 cells in the fixed order; `Hyp ID` matches its regex and is unique within this ledger; `Service Key` matches its regex or is `host-level`; `Status` is exactly one of the seven enum literals, bare and unformatted; `Evidence / Reason` is non-blank whenever `Status` is not `untested`, and matches the required literal prefix for `not-executed`/`deferred-accepted`/`superseded`; `Source Ref` matches one of the three Source Ref forms; `Carried From` is blank or matches a Hyp ID that already exists earlier in this session's ledger history.
- **Reference resolvable** (mechanical, but requires cross-referencing other tables — still pure string/set-membership, no semantic judgment): an `evidence:EV-NNN` Source Ref's EV-ID exists as a row in `## Evidence Index`; a `scan:<label>#...` Source Ref's label exists in `## Session Evidence Files` (or matches a file already cited by an Evidence Index row); a `not-executed`/`deferred-accepted` row's cited `CE-NNN` exists as a row of the matching Type in `## Consent & Acceptance Log`; a non-blank `Carried From` value exists as a Hyp ID that appeared in an earlier phase's ledger.
- **Evidence semantically supports the claim** (**NOT mechanically checkable**): whether the material a Source Ref points to, or the prose in Evidence/Reason, actually substantiates the Observation, Hypothesis, or Status the row claims. No regex or hook can verify this — it is a matter of human judgment about whether the cited material truly means what the row says. This is handled by periodic **post-hoc human audit** (e.g. spot-checking a sample of `verified`/`ruled-out` rows against their cited evidence each session), never by the mechanical checks above. A row that is shape-valid and reference-resolvable is not thereby guaranteed to be substantively correct — see the invalid example below.

**Valid example row**:

```
| H-007 | 10.10.10.9:443/tcp | TLS handshake returns certificate CN "legacy-internal.local", issued 2014, self-signed | Self-signed/expired certificate on an internet-reachable service may indicate neglected TLS hygiene and could allow MITM if clients don't validate it (T1557 — Adversary-in-the-Middle) | verified | Captured handshake and confirmed the default client config ignores validation errors — promoted to EXP-009 | evidence:EV-004 | |
```

This passes shape validation (8 cells, valid Hyp ID, valid Service Key, a bare enum Status literal, non-blank Evidence/Reason) and reference-resolvable validation (assuming `EV-004` exists in the Evidence Index). It still is not proof the evidence truly supports the claim — that is left to post-hoc audit.

**Invalid example row** — shape-valid and reference-resolvable, but semantically a false positive (the exact filler pattern this grammar is designed to make visible to an auditor, even though a hook alone cannot reject it):

```
| H-008 | 10.10.10.9:443/tcp | insufficient data | this may be interesting | inconclusive | attempted testing, no result | scan:discovery-scan-1#L12 | |
```

A hook MUST reject this row on the **No Filler Credit** invariant if "insufficient data" matches its blocklist (a mechanical catch). But if the Observation were paraphrased to avoid the blocklist (e.g. "nothing notable found"), and `scan:discovery-scan-1#L12` is a real, resolvable line in a real registered evidence file — just one that has nothing to do with this service or observation — the row would pass every mechanical check (shape valid, reference resolvable) while still being invalid data. This is exactly the gap that **post-hoc human audit** exists to close; it is not a claim that any hook implementation in this repository currently performs this check, since no hook has been implemented yet (see Open Issues in the implementation reports).

### Lifecycle

- **Discovery** creates the ledger: for each in-scope (or user-added) service actually observed in scan output, record what was seen and derive one or more hypotheses from it, assigning new `H-NNN` IDs. Newly derived hypotheses start at `untested` unless the scan output itself already contains enough evidence to mark one `verified` or `ruled-out` on the spot. Services with no observation are resolved as `deferred-accepted` gaps, not left as filler rows.
- **Validation** is the sole consumer of exploratory tasks: every exploratory VTT task must cite the Hyp ID that grounds it. `untested` and `inconclusive` rows are retested; each row is driven to `verified`, `ruled-out`, `inconclusive`, `not-executed`, `deferred-accepted`, or `superseded` before the phase can complete. A hypothesis that resolves to something independently exploitable is promoted to its own Exposure ID via in-place registration — the ledger row then records that Exposure ID as its Evidence.
- **Mobilization** reads the ledger for context on every exposure it plans a fix for, and may append new rows — never replace or edit existing ones in place beyond Status/Evidence — when an in-session quick-fix check surfaces a new observation (e.g. the fix check reveals an additional misconfiguration). Any row Mobilization appends is written to, and read back from, the authoritative snapshot (see below) exactly like any other phase; Mobilization is not required to resolve what it appends (see Phase-Specific Completion Conditions).
- On backtrack, the ledger section is **replaced** in content (statuses/evidence updated), never emptied — the ID-stability invariant still applies across the backtrack.

### Ledger Snapshot Authority

The ledger has exactly **one** authoritative, currently-live copy per session: the table under the top-level `## Observation–Hypothesis Ledger` section of `ctem-state.md` (a sibling of `## Phase Summaries`, not nested inside any individual Phase Summary — see the template in `ctem-state.md`). Every phase that creates, reads, updates, or carries forward ledger rows reads from and writes to this one top-level section directly.

Each phase's own Phase Summary (`### Discovery Summary`, `### Validation Summary`, `### Mobilization Summary`) still displays a `#### Observation–Hypothesis Ledger` subsection for human readability under the fixed heading above — but that copy is a **read-only rendered snapshot**, written once by copying verbatim from the authoritative top-level section at the moment that phase completed, and never touched again afterward. It is never itself the write target, and a later phase must never read it back as the source of truth.

**Expected divergence vs. corruption** — these are different situations with different handling, and must not be conflated:
- **Expected divergence** (the normal case): the live top-level section keeps changing after a given phase's snapshot was taken (a later phase adds rows, resolves statuses, etc.). A Phase Summary's embedded snapshot legitimately falls behind the live table from that point on — this is the snapshot doing its job (showing the state as of that phase's completion for historical comparison) and is never "corrected" by overwriting it with the current live table. Overwriting a past phase's snapshot after the fact would destroy the exact historical baseline the snapshot exists to preserve.
- **Corruption** (the error case): an embedded snapshot was itself directly edited, truncated, or otherwise no longer matches what the top-level section actually contained at the moment that phase completed (verifiable from the Transition Log timestamp and any available history) — this is a data-integrity bug, not divergence, and only in this specific case is the top-level section's state at that historical moment authoritative for re-deriving the one corrupted snapshot. This is not an invitation to re-sync every embedded snapshot to the current live table whenever they differ from it — that difference is expected and desired.

**Backtrack, revalidation, and cross-phase reads**: whenever `/ctem-flow` or any phase skill re-enters a phase — a `manual-backtrack`, a `revalidate` re-run, or re-reading upstream context at the start of any phase — it MUST read the current top-level `## Observation–Hypothesis Ledger` section, never an older embedded snapshot from a previous phase's Summary. This is what guarantees that Hyp IDs and rows added by any phase since the original Discovery run (including a prior Validation pass, or a Mobilization quick-fix observation) are never lost or silently reverted to an earlier state. Validation in particular must read the top-level section at Step 0, not reconstruct the ledger from the Discovery Summary's embedded copy alone — the Discovery Summary copy will not contain any rows a prior Validation pass already added.

### Worked Examples (generic — do not copy as a checklist)

These use an invented service name and must not be read as "the things to check for this service type." They illustrate the *reasoning pattern* (observation → hypothesis → status), which must be re-derived from whatever is actually observed on any given target.

#### Observation–Hypothesis Ledger

| Hyp ID | Service Key | Observation | Hypothesis | Status | Evidence / Reason | Source Ref | Carried From |
|--------|-------------|-------------|------------|--------|--------------------|-------------|---------------|
| H-001 | 10.10.10.5:7777/tcp | Banner returned on connect: AcmeFlow-Agent/2.1 ready, auth required, a non-standard challenge-response handshake not matching any documented protocol (invented example service) | Custom/undocumented auth handshakes are a common place for hardcoded or default credentials to survive (T1078 — Valid Accounts; PTES Vulnerability Analysis) | verified | Attempted the vendor default handshake sequence; service accepted it without a real secret and returned an authenticated session token — promoted to EXP-004 | evidence:EV-002 | |
| H-002 | 10.10.10.5:7777/tcp | Unauthenticated GET /status on the same service returned internal hostnames and an internal build identifier | Debug/status endpoint left reachable without auth may indicate a broader misconfiguration pattern on this service, and aids further reconnaissance (PTES Intelligence Gathering) | verified | Confirmed via direct request in Validation; output showed the same internal hostnames with no auth header sent — promoted to EXP-005 (information-disclosure) | evidence:EV-003 | |
| H-003 | 10.10.10.5:7777/tcp | Service also advertises an undocumented secondary port in its banner, but it was filtered by the perimeter firewall during this session's scan window | Hypothesis cannot be tested this session because the port is unreachable from the current vantage point | inconclusive | Attempted a direct connection to the advertised secondary port; connection timed out — inconclusive whether the port is closed or just filtered from this vantage point | scan:discovery-scan-1#L47 | |
| H-004 | 10.10.10.5:8081/tcp | No scan coverage was obtained for this in-scope service this session due to a time-boxed engagement window | Unknown — no observation available to hypothesize from | deferred-accepted | ACCEPTED (user, 2025-01-01T00:00): engagement window closed before this service could be scanned; acceptable residual risk for this session (event: CE-001) | gap-accepted | |
| H-005 | 10.10.10.5:7777/tcp | The service's default handshake accepted an empty secret (see H-001); the resulting session token's scope suggested a privileged follow-on action might be reachable | A privileged action may be reachable from the same session without further authentication, which would escalate H-001's impact (T1078 — Valid Accounts, privilege-escalation follow-on) | not-executed | DECLINED (user, 2025-01-02T09:15): user declined to attempt the privileged action against production-adjacent infrastructure this session (event: CE-002) | evidence:EV-002 | |
| H-006 | 10.10.10.5:9090/tcp | Service returned a generic "service unavailable" banner with no version string on first probe | Banner suppression could indicate a hardened deployment, or simply a slow-starting service that hadn't finished initializing when probed | superseded | superseded by H-007 — re-probe showed the service had not finished starting up, not a hardened/suppressed banner | scan:discovery-scan-1#L52 | |
| H-007 | 10.10.10.5:9090/tcp | Re-probed after a delay: full banner returned, `MgmtConsole/4.0`, with an exposed default-credentials login form | A reachable management console with a known default-login form is a strong candidate for default/weak credential testing (T1078 — Valid Accounts) | verified | Attempted the vendor default credential pair; login succeeded — promoted to EXP-006 | evidence:EV-005 | H-006 |

## State File Format

`ctem-state.md` follows this exact structure (see the template in `ctem-state.md`).
