# VTT Protocol — Validation Testing Tree Format & Rules

This reference defines the format, states, initialization logic, update rules, and attack path conventions for the Validation Testing Tree (VTT) used in CTEM Phase 4.

## Origin

The VTT is adapted from PentestGPT's PTT (Penetration Testing Tree). PTT uses a layered task structure (`1, 1.1, 1.1.1`) with status tracking to guide penetration testing. VTT applies the same structural concept but starts from a prioritized exposure list rather than blank-target reconnaissance.

---

## VTT Format

### Tree Structure

```
VTT — Validation Testing Tree (Session <ID>, Target: <host>)
1. Validate EXP-XXX: <Title> (Adjusted: <severity>) — [status]
   1.1 <validation sub-task> — [status]
   1.2 <validation sub-task> — [status]
       1.2.1 <deeper sub-task> — [status]
2. Validate EXP-YYY: <Title> (Adjusted: <severity>) — [status]
   2.1 <validation sub-task> — [status]
3. Explore <Service/Port>: <exploration description> — [status]
   3.1 <exploratory sub-task> — [status]
   3.2 <exploratory sub-task> — [status]
N. Attack Path Analysis — [status]
   N.1 AP-001: <chain description> — [status]
   N.2 AP-002: <chain description> — [status]
```

### Naming Conventions

| Element | Format | Example |
|---------|--------|---------|
| Validation root task | `Validate EXP-XXX: <Title> (Adjusted: <severity>)` | `Validate EXP-001: FileSvc Path Handling Flaw (Adjusted: critical)` |
| Exploratory root task | `Explore <Service/Port>: <description>` | `Explore HTTP/80: Web Application Deep Scan` |
| Attack path root task | `Attack Path Analysis` | Always the last root-level item |
| Attack path entry | `AP-NNN: <chain description>` | `AP-001: leaked storage-bucket key → internal API token → internal service access` |

### Task Numbering

- Root-level tasks: sequential integers starting from 1.
- Sub-tasks: dot notation following the parent (`1.1`, `1.2`, `1.2.1`).
- Numbering is positional — if a root task is removed or completed, numbers are not reassigned.
- New root tasks (from newly discovered exposures) are appended before the Attack Path Analysis section.

---

## Task States

| State | Symbol in VTT | Definition |
|-------|--------------|------------|
| `to-do` | `[to-do]` | Not yet started. Available for execution. |
| `in-progress` | `[in-progress]` | Tester is currently executing this task. |
| `completed` | `[completed]` | Results received and analyzed. Task is done. |
| `not-applicable` | `[not-applicable]` | Skipped because preconditions are not met, or superseded by other results. |

### State Transitions

```
to-do → in-progress    (user begins execution)
in-progress → completed (results received and analyzed by VPM/VRM)
to-do → not-applicable  (precondition failed or task no longer relevant)
in-progress → not-applicable (partial execution revealed task is irrelevant)
```

### Root Task Completion

A root-level validation task (e.g., `Validate EXP-001`) is marked `[completed]` when:
- All its sub-tasks are either `completed` or `not-applicable`, AND
- A final validation judgment has been assigned: `confirmed`, `false-positive`, or `inconclusive`.

Append the judgment to the root task:
```
1. Validate EXP-001: FileSvc Path Handling Flaw (Adjusted: critical) — [completed → confirmed]
```

---

## VTT Initialization

### Input

- The Prioritized Exposure List from Phase 3, containing for each exposure: Exposure ID, Title, Adjusted Severity, Exploitability classification, Affected Service.
- The Observation–Hypothesis Ledger (see `ctem-state-protocol.instructions.md`), which is the **sole source** of exploratory tasks — every "Explore" task in the VTT must cite the Hyp ID it is grounded in. The VTT must never add an exploratory task for a service, or a technique against a service, that is not backed by a ledger row with a real observation. Services the user has not approved (Discovery's `No` or `Unexpected` In-Scope values) never get exploratory tasks.

### Initialization Rules

1. **Create validation tasks** — one root task per open exposure, ordered by Adjusted Severity descending (critical first, then high, medium, low). Ties are broken by Raw Severity.

2. **Generate validation sub-tasks per exposure** based on the exposure type:

   | Exposure Type | Typical Sub-tasks |
   |--------------|-------------------|
   | `vulnerability` (with CVE) | Confirm service version, execute specific CVE PoC, test related variants |
   | `misconfiguration` | Verify the observed setting, compare it with the vendor-documented state, test whether it can be exploited as observed |
   | `information-disclosure` | Confirm the information is accessible, assess what is disclosed, check if it enables further attacks |
   | `outdated-software` | Confirm the version, look up that exact version in public sources, and test with the least intrusive check an applicable advisory describes |

3. **Generate exploratory tasks — one per `untested` or `inconclusive` ledger row**, not one per service. For each such row:
   - Create (or reuse) a root-level "Explore `<Service Key>`" task.
   - Add one sub-task per row, phrased as a direct test of that row's hypothesis, and cite the Hyp ID, e.g. `3.1 Test whether the custom handshake accepts an unauthenticated sequence (H-001) — [to-do]`.
   - Do not invent additional sub-tasks beyond what the ledger's hypotheses call for. If, while testing, a genuinely new observation surfaces (e.g. an unexpected response reveals a new attack surface), first add the new observation and hypothesis as a new ledger row (see the state protocol's Lifecycle rules), then add the corresponding VTT sub-task citing that new Hyp ID — never add a VTT task "because this service type usually also has X" without a backing observation.

   There is no per-service technique table: every test is derived from what was observed, using the same observation-to-hypothesis derivation for every service (details and commands in `validation-tools.md` Section 1):

   | Observation (from the ledger row) | How to derive the test |
   |-------------|----------------------|
   | A banner or version string naming a product and version | Look up that exact product and version in public vulnerability sources; test the hypothesis with the least intrusive check the advisory describes |
   | A capability, verb, command or method the service advertises | Probe whether that operation works without authenticating, and which authentication modes the service says it accepts |
   | A reachable path, parameter or endpoint | Test the input-handling behaviour the observation points to (does it accept unexpected input, does it disclose data) |
   | A configuration or protocol setting visible in the output (e.g. weak algorithm, permissive option) | Verify the setting directly and judge whether it can be abused as observed |
   | A login surface | Credential testing only with explicit individual consent and a user-supplied or scoped wordlist; never a built-in default-credential table |
   | Anything else unexpected (including no banner, no version and no known verb) | Record one observation and form only a conservative hypothesis (e.g. "the port accepts connections but returns nothing: is something filtering or wrapping it?"). Run one minimal probe; if it yields nothing further, mark the row `inconclusive` and, if nothing else can be tested, use `accept-gap` (consent per the state protocol). Do not loop by re-recording the same observation |

   If the ledger has no row calling for a given test, do not add it.

4. **Attack Path Analysis** — always the last root-level item. Initially contains only the header:
   ```
   N. Attack Path Analysis — [to-do]
      (populated dynamically as exposures are confirmed)
   ```

### Initialization Example

This example uses an invented service and invented ledger rows to show the *pattern*: validation tasks still come from the Prioritized Exposure List, but every exploratory task traces to a specific ledger Hyp ID rather than a per-service checklist.

```
VTT — Validation Testing Tree (Session S-002, Target: 10.10.10.5)
1. Validate EXP-004: AcmeFlow Sync Agent Accepts Unauthenticated Handshake (Adjusted: critical) — [to-do]
   1.1 Confirm the handshake without credentials still succeeds against the live service — [to-do]
   1.2 Assess what the resulting session grants access to — [to-do]
2. Validate EXP-005: AcmeFlow Sync Agent Unauthenticated Status Endpoint (Adjusted: medium) — [to-do]
   2.1 Confirm /status is reachable without auth and capture full response — [to-do]
   2.2 Assess what internal information it discloses — [to-do]
3. Explore 10.10.10.5:7777/tcp — [to-do]
   3.1 Test whether a secondary advertised port is reachable from an alternate vantage point (H-003) — [to-do]
4. Attack Path Analysis — [to-do]
   (populated dynamically as exposures are confirmed)
```

---

## VTT Update Rules

### After Each Validation Result

1. **Mark the specific sub-task** as `[completed]`.
2. **If the result reveals new sub-tasks** (e.g., a directory listing reveals new paths to test):
   - Add new sub-tasks under the appropriate parent.
   - Number them sequentially after existing siblings.
3. **If the result makes other tasks irrelevant** (e.g., service is confirmed patched):
   - Mark those tasks as `[not-applicable]`.
4. **If a NEW FINDING is discovered**:
   - For minor: create a new root-level validation task (before Attack Path Analysis) with appropriate sub-tasks. Mark it `[to-do]`.
   - For major: add a note in the VTT and alert the user.
5. **If an exposure is confirmed**: check the Attack Path Analysis section for potential chains. If a chain becomes possible, add it.

### VTT Pruning

To keep the VTT readable:
- Collapse fully completed root tasks to a single line with their judgment:
  ```
  1. Validate EXP-001: FileSvc Path Handling Flaw (Adjusted: critical) — [completed → confirmed]
  ```
- Only expand active (to-do / in-progress) tasks when displaying the full VTT.
- When displaying incremental updates, show only: the completed task, any changes, and the next task.

---

## Attack Path Format

### Path Entry

```
AP-NNN: <short chain description>
  Chain: EXP-XXX → EXP-YYY → EXP-ZZZ
  Steps:
    1. <first step description> (EXP-XXX: <status>)
    2. <second step description> (EXP-YYY: <status>)
    3. <third step description> (EXP-ZZZ: <status>)
  Combined Impact: <severity level>
  Status: confirmed / partial / theoretical
```

### Path Status Definitions

| Status | Definition |
|--------|-----------|
| `confirmed` | Every link in the chain has been validated (all referenced exposures are `confirmed`). |
| `partial` | Some links validated, others remain `to-do` or `inconclusive`. |
| `theoretical` | Chain logic is sound based on confirmed exposures, but the connecting steps have not been tested. |

### Path ID Assignment

- Format: `AP-NNN` (zero-padded three digits).
- Sequential within the session, starting at `AP-001`.
- Once assigned, an AP-ID is not reused even if the path is later invalidated.

### Combined Impact Assessment

The combined impact of an attack chain is assessed as follows:
- **Base**: the highest Adjusted Severity among all exposures in the chain.
- **Escalation**: if the chain achieves access beyond what any individual exposure provides (e.g., individual exposures are `high` but the chain achieves full admin access), the combined impact may be escalated up to one level above the base.
- **Cap**: combined impact cannot exceed `critical`.

---

## Dependency Tracking

### Parallel vs. Sequential Tasks

VRM should classify each to-do task as:

| Type | Criteria | User Guidance |
|------|----------|---------------|
| **Parallelizable** | No dependency on the outcome of other to-do tasks. Different services or independent tests. | List all at once; user picks execution order. |
| **Sequential** | Depends on the result of another task. E.g., "test credentials found on a file service" depends on enumerating that service. | Present only after the prerequisite is completed. |

### Dependency Notation (internal)

When a task depends on another, VRM notes it internally:
```
4.3 Test for SQLi on /search page — [to-do] (depends: 4.1 directory enum)
```

The dependency annotation is for VRM's internal tracking. When presenting to the user, simply order tasks appropriately and explain dependencies in natural language:
> *"Task 4.3 (SQL injection testing) depends on discovering target pages in task 4.1 (directory enumeration). Please complete 4.1 first."*
