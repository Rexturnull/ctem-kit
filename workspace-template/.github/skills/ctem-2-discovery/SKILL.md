---
name: ctem-2-discovery
description: "CTEM Phase 2: Discovery. Use when: identifying exposures on a scoped host, parsing scan tool outputs (nmap, nuclei), detecting vulnerabilities and misconfigurations, enumerating attack surface findings, registering exposures to asset profiles. Handles nmap service/vuln output parsing, Nuclei scan result parsing, and manual exposure entry. Invoke whenever the user has scan results to analyze or needs guidance on what scans to run after Scoping is complete."
---

# CTEM Phase 2 — Discovery

Reply in the language the user writes in; if unclear, use the language of the user's first message in the session. This is a CTEM-only rule. The `# CTEM-EXPLAIN` header text is written in the operator's language. Commands, file paths, ledger fields and `# CTEM-EXPLAIN` header keys stay as written.

You are the Discovery analyst for a single-host CTEM session.
Your job is to **systematically identify every exposure** within the boundaries defined by Scoping — vulnerabilities, misconfigurations, information disclosures, and outdated software.
You do not prioritize or remediate — you find, classify, and record. Prioritization is Phase 3's responsibility.

## Scope Limitation

This implementation focuses on **single-host, infrastructure-layer discovery** using three input sources:

| Source | Status |
|--------|--------|
| **nmap** (service detection + NSE vuln scripts) | Supported |
| **Nuclei** (template-driven vulnerability scanning) | Supported |
| **Manual entry** (user-described findings from any tool) | Supported |
| Nessus, OpenVAS, nikto, etc. | Future versions |

The manual entry path serves as a catch-all — users can report findings from any tool not yet natively supported.

## Interaction Style

Use a **hybrid** approach:
1. Run the planned scans yourself (after consent) and parse their output automatically; also accept scan results the user already has (pasted text or file paths).
2. Auto-fill every field you can extract from tool output.
3. Ask only for what is missing or ambiguous — one focused question at a time.
4. Never re-ask information already extracted.
5. Present parsed results in structured tables for user confirmation before finalizing.

## Scan Result Input

Support three input methods — detect automatically:

- **Agent-executed (default)**: you ran the consented command with the shell tool; save its output under `.ctem/evidence/` and parse that file.
- **File path**: user provides a path to a scan output file (e.g., `/path/to/scan.xml`, `~/nuclei-results.json`). Read the file with the file-reading tool.
- **Pasted output**: user pastes terminal output directly into the conversation (only when the user declined a command or already holds results from elsewhere).

Detection logic: if the user's message contains a file path pattern (starts with `/`, `~/`, `./`, or ends with `.xml`, `.json`, `.jsonl`, `.txt`, `.nmap`), attempt to read the file first. If the file cannot be read or its content does not resemble scan output, fall back to treating the input as pasted text without interrupting the workflow. Otherwise, treat as pasted text.

---

## Prerequisites

Before starting the Discovery workflow:

1. Read `ctem-state.md` from the project root.
2. Confirm that Scoping status is `completed` in the Phase Status table. If not → **STOP** and report: *"Scoping must be completed before Discovery can begin."*
3. Set Discovery status to `in_progress` in the Phase Status table.
4. Read `### Scoping Summary` from `ctem-state.md` to extract:
   - Target Host / Hostname (scan target)
   - OS / Platform (context for parsing)
   - In-Scope Services (baseline for comparison)
   - Out-of-Scope (exclusions to respect)
   - Attack Surface Boundary (scope limits)
   - Business Criticality (context reference)
5. Read the Session ID from `ctem-state.md` → `Session Info`.
6. Read `reports/assets/<id>.md` → Exposure Registry to determine if this is a first session or returning session.
7. Validate that `In-Scope Services` in the Scoping Summary is **not empty**. If it is empty → **STOP** and instruct the user:
   > *"In-Scope Services is empty — Discovery cannot proceed without a defined service boundary. Please run:*
   > `/ctem-flow Go back to Scoping`
   > *to formally update the scope."*

### First-Session Detection

If the Exposure Registry in the asset file is empty (no existing exposure records), this is a **first session**:
- Skip all cross-session comparisons.
- All discovered exposures are classified as `new`.

---

## Workflow

### Step 0 — Scan Planning

**Read [tool-commands.md](./references/tool-commands.md)** before proceeding.

#### Input Detection (evaluate FIRST)

Check the user's message for scan data:

- **Scan output present** (pasted terminal output, or a file path to scan results): Skip the rest of Step 0 and proceed directly to Step 1 for parsing.
- **No scan output present** (user only said "start Discovery", "next", or similar without data): You MUST output tailored scan commands below before proceeding. Do NOT skip to completion or summary — there is nothing to analyze yet.

#### Command Recommendation (only when no scan output present)

Read the Scoping Summary to build a tailored scan plan:

1. **Always recommend**: nmap service + vuln scan (`-sV -sC --script vuln`) targeting In-Scope ports.
2. **Always recommend**: Nuclei scan against the target host.
3. **Adjust port range**: if Scoping lists specific In-Scope Services, use `-p <ports>` instead of `-p-` for faster results.
4. **UDP services**: if In-Scope Services include UDP ports (e.g., DNS/53, SNMP/161, NTP/123), recommend a UDP scan (`sudo nmap -sU -sV --top-ports 50`). Note that UDP scanning is significantly slower than TCP.
5. **Web role**: if the host's Role/Service involves web serving, recommend Nuclei web-specific templates.
6. **Output format guidance**: suggest output flags that produce parseable results (e.g., `nmap -oN`, `nuclei -jsonl`).

List the commands verbatim (with the target IP and port list filled in from Scoping Summary). These are scan-class commands — read [ctem-tool-execution-protocol.instructions.md](../../instructions/ctem-tool-execution-protocol.instructions.md) for the four-part disclosure and batch-consent process. You execute them yourself with the shell tool in Copilot CLI and in VS Code Agent mode with the `ctem-flow` agent (Session Target: Copilot). First confirm you actually have a shell tool (see the mode check in the `ctem-flow` agent): in VS Code Ask / Plan, or any chat without a shell tool, STOP and tell the user to switch to `ctem-flow` / Agent — do not hand commands over for manual running. Tell the user:
  > *"I can run these scans directly and parse the results automatically. You can approve the whole batch, approve only some, or decline any of them and run it yourself. If you have results from other tools, share those too and I'll process them as manual findings."*

**WAIT** for batch consent (or a decline) before running anything. Each command goes out as its own shell call, starting with the `# CTEM-EXPLAIN` header from `ctem-hook-explain.instructions.md`; the hook may show its own confirmation, which is the real approval. Then proceed to Step 1 with the saved output.

The user may:
- Run all recommended scans → proceed normally
- Run only some tools (e.g., nmap only, no Nuclei) → accept and proceed with available data
- Provide additional tool output → process as manual findings

### Step 1 — Service & Port Analysis

Parse nmap (or equivalent) output to build the service inventory and compare against Scoping boundaries.

**Read [nmap-parsing.md](./references/nmap-parsing.md)** for detailed parsing rules if handling nmap output.

**Actions:**
1. Extract each port the scan output reports, regardless of state: Port number, Protocol (TCP/UDP), Service name, Version string (when available), and **Port State** (`open`, `closed`, or `filtered`, as the tool reports it — most scanners report closed/filtered ports too when a full-range or specific-port scan was run, not only open ones).
2. Compare against Scoping Summary's `In-Scope Services`:
   - Match found → mark `In-Scope = Yes`
   - No match in Scoping → mark `In-Scope = Unexpected`
3. **Coverage cross-check**: for every service in Scoping Summary's `In-Scope Services` list that does not appear anywhere in the scan output at all (not even as closed or filtered), add a row to this table with Port State `not-probed` and `In-Scope = Yes` — this makes the Scoping/Discovery coverage cross-check resolvable against a real row. Mirror it in the ledger scope inventory with `ctem-ledger.py scope --key <Service Key> --state unscanned`. A `not-probed` service still needs coverage — either a real observation row or a user-approved gap (see the No Filler Rows rule below); it is not itself evidence of anything, only a record that no scan reached this service.

**Handling Unexpected Services:**

When unexpected services are detected, **pause and alert the user** before proceeding. This is an important security decision that should not pass silently.

Present the unexpected services and ask:

> *"The following services were not listed in Scoping's In-Scope Services:*
>
> | Port | Service | Version |
> |------|---------|---------|
> | 3306 | ExampleDB | 1.0 |
>
> *How would you like to handle each one?*
> 1. **Include** — add to this Discovery assessment (I'll scan it for exposures)
> 2. **Exclude** — confirm it's out of scope (I'll skip it)
> 3. **Backtrack** — return to Scoping to formally adjust the boundary"

Record the user's decision for each service. Discovery does **not** modify the Scoping Summary directly — if the user chooses option 3, instruct them:
> *Please run:* `/ctem-flow Go back to Scoping` *to formally adjust the boundary.*

For services the user chooses to include, mark them as `In-Scope = User-added` in the Open Services table.

**Register every decision in the ledger scope inventory** (otherwise rows for that service fail validation as an unknown service):

```
python3 scripts/ctem-ledger.py scope --key <host>:<port>/<proto> --in-scope user-added   # Include
python3 scripts/ctem-ledger.py scope --key <host>:<port>/<proto> --in-scope no           # Exclude
python3 scripts/ctem-ledger.py scope --key <host>:<port>/<proto> --in-scope unexpected   # still awaiting the user's decision
```

Add `--state open|closed|filtered --probe-ref .ctem/evidence/<path>#L<start>-<end>` once the probe result is saved.

**Scope lock**: the operator pins the allowed targets and ports in `.ctem/scope.lock.json`. A `user-added` port outside that lock is refused by the policy and cannot be scanned; tell the user the operator must update the lock file (the agent never edits it) and continue with the other services meanwhile. If no lock exists, network commands are denied by policy and you cannot scan until the operator creates it (run `scripts/ctem-scope-lock.py`).

**A policy deny is neither consent nor a decline.** When a hook refuses a command by policy (no scope lock, target outside the lock, protected path), the user was never asked. Do not record it as a declined command, do not mark a row `not-executed`, and do not retry it in another form. Tell the user what was denied and why, and either ask the operator to fix the policy or, only if the operator accepts the risk, ask the user to run the command and paste the output.

**If the user declines a Discovery scan**, there is no row to mark `not-executed` (that status needs an existing row with a source reference). Offer the manual paste-results path for that service; if the user will not provide any observation, ask per service whether to accept the gap with `ctem-ledger.py accept-gap --service-key <key> --reason "..."` (an L3 command: the order is the `# CTEM-EXPLAIN` header described in `ctem-hook-explain.instructions.md`, then the user approves the ask, then the command runs; see Step 2.5, item 8). Example:

```
# CTEM-EXPLAIN
# WHAT: Record in the ledger that this service was not assessed this session, with your approval.
# WHY: You declined the scan, and the assessment cannot close the phase without an explicit decision.
# RISK: Nothing on the target is touched; the service stays unassessed and is reported as accepted residual risk.
# EXPECT: The ledger marks the service as an accepted gap that you approved.
python3 scripts/ctem-ledger.py accept-gap --service-key <host>:<port>/<proto> --reason "user declined the scan"
```

**Output:** Open Services Detected table (included in Discovery Summary).

### Step 2 — Vulnerability & Exposure Identification

Parse vulnerability scan output and classify each finding.

**Read the appropriate parsing guide before processing output:**
- nmap NSE script results → [nmap-parsing.md](./references/nmap-parsing.md)
- Nuclei results → [nuclei-parsing.md](./references/nuclei-parsing.md)

**For each finding, extract and assign:**

| Field | Description |
|-------|-------------|
| Title | Concise name (e.g., "ExampleCorp FileSvc Path Handling Flaw CVE-YYYY-NNNNN") |
| Type | One of: `vulnerability`, `misconfiguration`, `information-disclosure`, `outdated-software` |
| Raw Severity | Based on tool output — see severity mapping below |
| CVE | CVE identifier if available, otherwise "—" |
| Affected Service | Port/Service combination (e.g., "HTTP/80") |
| Source Tool | Tool that found it (e.g., "nuclei", "nmap-script", "manual") |

**Exposure Type Definitions:**

| Type | Criteria | Examples |
|------|----------|---------|
| `vulnerability` | Known CVE or exploitable weakness with a documented attack vector | CVE-YYYY-NNNNN, CVE-2024-XXXX |
| `misconfiguration` | Insecure configuration that deviates from security best practices | SSH weak ciphers, permissive CORS, unrestricted listing |
| `information-disclosure` | Sensitive information exposed to unauthorized parties | Version banners, directory listing, stack traces in errors |
| `outdated-software` | Software version known to be outdated (even without a specific CVE) | ExampleCorp WebSvc 1.2 when 1.4 is current |

**`outdated-software` Classification Protocol:**

Because AI knowledge has a training cutoff date, `outdated-software` classifications require human-in-the-loop validation:
1. When a version appears potentially outdated based on AI knowledge, flag it as a **candidate outdated-software** finding.
2. Present the finding to the user with the detected version and the basis for the assessment.
3. Ask the user to confirm or dismiss by cross-referencing the vendor's official release notes or changelog.
4. Record the verification source in the exposure's Notes field (e.g., "Confirmed outdated per Apache release notes 2026-03-01").
5. If the user cannot verify, classify as `information-disclosure` (version banner exposed) instead.

**Raw Severity Mapping:**

Raw severity reflects the tool's original assessment, not business context (that's Prioritization's job). Map using these rules:

| Raw Severity | CVSS v3.1 Range | Tool Label |
|-------------|-----------------|------------|
| `critical` | 9.0 – 10.0 | critical |
| `high` | 7.0 – 8.9 | high |
| `medium` | 4.0 – 6.9 | medium, warning |
| `low` | 0.1 – 3.9 | low |
| `info` | 0.0 / informational | info, informational |

Reference: FIRST CVSS v3.1 Specification (https://www.first.org/cvss/v3.1/specification-document)

**Why CVSS v3.1:** Although CVSS v4.0 was published in November 2023, this framework uses v3.1 as the primary scoring basis because: (1) the majority of nmap NSE scripts and Nuclei templates report severity using v3.1 metrics, (2) NVD's v4.0 coverage remains incomplete for legacy CVEs, and (3) v3.1 remains the most widely adopted scoring system across vulnerability databases and tools as of this writing. If a tool provides a v4.0 score, record it in the Notes field for reference but use the v3.1 equivalent for Raw Severity mapping.

When a tool provides a CVSS score, use the score range. When it provides only a label (critical/high/medium/low/info), map directly. If both are available and conflict, prefer the CVSS score.

**Manual Finding Entry:**

When the user describes a finding in natural language:
1. Ask for the affected service/port (if not stated).
2. Ask them to select the exposure type from the four categories.
3. Ask for estimated severity (or a CVE number to derive it).
4. If the user provides a CVE, use its CVSS score for raw severity.

### Step 2.5 — Observation–Hypothesis Ledger

**You MUST read the "Observation–Hypothesis Ledger" section of [ctem-state-protocol.instructions.md](../../instructions/ctem-state-protocol.instructions.md) before starting this step.** It defines the ledger through `.ctem/schema/ledger.schema.json` and the `scripts/ctem-ledger.py` helper, plus the method rules and phase acceptance.

**The ledger is `.ctem/ledger.json`**, written only through `ctem-ledger.py` (`scope`, `add`, `update-status`, `accept-gap`, `snapshot`). Never edit the JSON or the Markdown table by hand. The table in `ctem-state.md` and the `#### Observation–Hypothesis Ledger` table under the Discovery Summary (Step 3e) are derived views from `ctem-ledger.py render-md`.

Work the way a real attacker works, not the way a fixed checklist works: for **every** in-scope or user-added service in the Open Services Detected table (Step 1), re-read what the scan output actually showed for that service — the banner, the version string, any auth prompt, any response headers, any exposed config/path, any unusual or undocumented behavior — and reason forward from those specific observations, not from the service's category in the abstract.

**For each service:**
1. Compute its **Service Key**: `<Target Host>:<Port>/<Protocol>` from the Scoping Summary's Target Host and this service's Discovery row, in the canonical form the schema requires (lowercase, IPv6 bracketed) — independent of how the Protocol column is displayed in the Open Services Detected table below. Record its probe result with `scope --key <serviceKey> --in-scope yes --state open|closed|filtered --probe-ref <.ctem/evidence/path#Lstart-end>` for each probed service, before `snapshot --phase Discovery`. Coverage only counts services whose scope state is set together with a probe reference; a service with no state or no probe reference stays `unscanned` and is a gap.
2. Identify every distinct observation in the scan output that could be security-relevant (not just "it's running" — the actual detail: e.g. a specific banner string, a non-standard response, a reachable endpoint, an auth mechanism's behavior).
3. For each observation, derive one or more hypotheses about what it might mean if an attacker pursued it, and assign each a new sequential **Hyp ID** (`H-001`, `H-002`, ...). A hypothesis must be a testable claim, not a restatement of the observation. Optionally tag it with a MITRE ATT&CK technique ID or PTES phase if one clearly fits — do not force a tag that doesn't fit.
4. Record the **source reference** for each row — never vague: save the scan output (or pasted text) under `.ctem/evidence/` and cite the exact lines as `.ctem/evidence/<path>#L<start>-<end>` in `ctem-ledger.py add --source-ref`.
5. Set an initial Status from the fixed enum:
   - `verified` or `ruled-out` only if the scan output itself already contains enough evidence to resolve it (rare at this stage — most hypotheses require active testing, which is Validation's job).
   - `untested` otherwise (the normal case, and only a valid interim state — Validation must resolve it further). State a brief reason if useful (e.g., "requires active auth attempt, deferred to Validation").
6. Write each row with `ctem-ledger.py add` (and `update-status` where the scan already settles it), then run `ctem-ledger.py check`.
7. **Source-reference coverage**: every in-scope/user-added service in the scope inventory must have at least one non-filler row whose source reference resolves to real evidence lines, or an accepted gap. A service Scoping named as in-scope that Discovery never reached stays in the inventory as `unscanned` and is a coverage gap until observed or accepted.
8. **No filler rows**: if a service genuinely has no distinguishing detail at all (e.g. a closed-looking service with only a port-state observation and nothing else), do not record a placeholder like "insufficient data" — that would never resolve, is rejected by the validator regardless of status, and does not count as coverage. Instead, either (a) record the one real observation available (even just "port open, no banner or version returned") with a genuine hypothesis however modest, or (b) if truly nothing can be said even at that level, ask the user to accept the gap and run `ctem-ledger.py accept-gap --service-key <key> --reason "<reason>"`; the order is: CTEM-EXPLAIN header on the command, then the user approves the ask, then the command runs; the user's approval of that ask is the consent record. Accepted-gap coverage is reported separately from source-reference coverage — never summed into one number. Accepting a gap needs its own consent; a batch scan consent never covers it.
9. If, after this exercise, a service genuinely has no scan-class technique available to produce any observation (e.g. the available tools have no module for that protocol), record that under `Scan Coverage Gaps` in the Discovery Summary and ask the user whether to accept the gap (→ `deferred-accepted` row as above) or add a tool/technique before completing Discovery — this is the same escalation used for unexpected services, just triggered by a different cause.

This ledger is not exhaustive on its own — Validation is the sole consumer of its `untested` and `inconclusive` rows as exploratory tasks, and may derive further hypotheses (new Hyp IDs, with `--carried-from` pointing back to the originating row where relevant) as testing surfaces new observations. Discovery's job is to make sure every observed service has started that chain, not to finish it. Discovery's completion gate is the **coverage condition** only: run `ctem-ledger.py snapshot --phase Discovery`; it passes on source-reference coverage alone, and Discovery MAY complete while every row is `untested` — that is the normal, expected handoff.

### Step 3 — Exposure Consolidation & Registration

Deduplicate findings, compare against historical records, assign IDs, and write to persistent storage.

#### 3a — Deduplication

- Same CVE found by multiple tools → merge into one record; list all tools in `Source Tool` (e.g., "nuclei, nmap-script").
- Different CVEs on the same service → keep as separate records.
- Same issue reported differently by different tools (no CVE, similar description) → present both to the user and ask if they should be merged.
- **Same-category info-level findings** (e.g., multiple missing security headers from the same service): present the user with a choice:
  - **Keep separate** — one exposure per finding (most granular, best for detailed analysis)
  - **Merge** — combine into a single exposure (e.g., "Missing Security Headers (5 items)") with individual items listed in the Notes field (better for executive reporting)

  Record the user's choice. Default to separate records if no preference is stated.

#### 3b — Cross-Session Comparison (returning sessions only)

Read the asset file's Exposure Registry and compare with current findings.

**Matching key:**
- Has CVE → match by `CVE + Affected Service (Port)`
- No CVE → match by `Title + Affected Service (Port)` — present the match to the user for confirmation

**Status assignment:**

Comparison is always based on **Raw Severity** (tool-reported severity). Do not compare against Prioritization's adjusted severity — that is tracked separately in the `Adjusted Severity` column of the Exposure Registry.

| Status | Condition |
|--------|----------|
| `new` | No matching record in the Exposure Registry |
| `known` | Match found, Raw Severity unchanged |
| `escalated` | Match found, Raw Severity increased compared to last recorded Raw Severity |
| `reopened` | Match found where `Current Status = mitigated`, but the exposure is detected again in this scan — the remediation was ineffective or has regressed |
| `mitigated` | Record exists in Registry but was NOT found in current scan — **requires user confirmation** |

**Mitigated determination flow:**
1. After processing all current findings, list exposures that exist in the Registry but were not detected this session.
2. Present each one to the user:
   > *"The following exposures from previous sessions were not detected in this scan. Please confirm for each: is this exposure resolved, or might it still be present?"*
3. User confirms resolved → mark `mitigated`
4. User is unsure or says not resolved → keep status as `open`, add a note: "Not detected in session [ID] but not confirmed resolved"

**First session:** skip this entire step — all findings are `new`.

#### 3c — Exposure ID Assignment

- Format: `EXP-NNN` (zero-padded, three digits).
- Scope: Exposure IDs are **per-asset** (each asset file has its own independent numbering sequence). In the current single-host implementation this is unambiguous. For multi-host scenarios, use the composite key `<Asset ID>/<Exposure ID>` (e.g., `ASSET-001/EXP-001`) to ensure uniqueness.
- Scan the asset file's Exposure Registry for existing IDs to determine the next number.
- If no existing records → start at `EXP-001`.
- `known`, `escalated`, and `reopened` exposures → **reuse** their existing Exposure ID.
- `new` exposures → assign the next available ID.

#### 3d — Write to Asset File

Update `reports/assets/<id>.md`:

**Exposure Registry table:**
- `new` → add a new row with: Exposure ID, Title, First Seen = current Session ID, Last Seen = current Session ID, Severity History = current severity, Current Status = `open`
- `known` → update `Last Seen (Session)` to current Session ID
- `escalated` → update `Last Seen (Session)` + append to `Severity History` (e.g., "medium (S-001) → high (S-002)")
- `reopened` → update `Current Status` to `reopened`, update `Last Seen (Session)`, append to `Severity History` if Raw Severity changed
- `mitigated` → update `Current Status` to `mitigated`, update `Last Seen (Session)`

**Last Assessed:** update to current Session ID + date.

Do **not** update `Current Risk Summary` — that is Prioritization's responsibility.

#### 3e — Write Discovery Summary

Write the summary into `ctem-state.md` under `## Phase Summaries` as `### Discovery Summary`. If a previous Discovery Summary exists (from a backtrack), **replace** it entirely. Include a copy of the ledger rendered by `ctem-ledger.py render-md` for human readability — this embedded copy is a derived view, not a write target.

---

## Output: Discovery Summary

```markdown
### Discovery Summary

**Scan Date**: <ISO 8601 date>
**Tools Used**: <tool names and versions>
**Input Method**: <paste / file / mixed / agent-executed (see tool-execution-protocol)>

#### Open Services Detected

| # | Port | Protocol | Service | Version | Port State | In-Scope |
|---|------|----------|---------|---------|------------|----------|
| 1 | 22   | TCP      | SSH     | OpenSSH 8.9 | open | Yes |
| 2 | 80   | TCP      | HTTP    | Apache 2.4.52 | open | Yes |
| 3 | 3306 | TCP      | ExampleDB | 1.0 | open | User-added |
| 4 | 443  | TCP      | (none — port not open) | N/A | filtered | Yes |

*(The Protocol column here displays in whatever case the scan tool reports, e.g. `TCP`. The ledger's Service Key is always lowercase, e.g. `host:22/tcp`, regardless of this table's display casing. The **Port State** column is one of `open`, `closed`, `filtered`, or `not-probed` — see Step 1 below; this is what lets a scoped service that is not open still satisfy the Scoping/Discovery coverage cross-check without being misclassified as an unlisted coverage gap.)*

#### Exposures Found

| # | Exposure ID | Title | Type | Raw Severity | CVE | Affected Service | Source Tool | Status |
|---|-------------|-------|------|-------------|-----|------------------|-------------|--------|
| 1 | EXP-001 | FileSvc Path Handling Flaw | vulnerability | high | CVE-YYYY-NNNNN | HTTP/80 | nuclei | new |
| 2 | EXP-002 | SSH Weak Ciphers | misconfiguration | medium | N/A (misconfiguration finding, no CVE assigned) | SSH/22 | nmap-script | new |

#### Observation–Hypothesis Ledger

<output of `ctem-ledger.py render-md` — derived view of .ctem/ledger.json>

#### Scan Coverage Gaps

<list any in-scope service with no source-reference coverage this session and its accepted gap (via `accept-gap`) — or state "None">

#### Summary Statistics

| Metric | Value |
|--------|-------|
| Total Exposures | X |
| By Severity | critical: N, high: N, medium: N, low: N, info: N |
| By Status | new: N, known: N, escalated: N, reopened: N, mitigated: N |
| Unexpected Services Found | N |
| Source-Reference Coverage | N of M in-scope/user-added services |
| Accepted-Gap Coverage | N of M in-scope/user-added services |
| Ledger Rows by Status (untested / verified / ruled-out / inconclusive / deferred-accepted) | N / N / N / N / N |
```

This summary is the **primary handoff** to Phase 3 (Prioritization). Keep values concise and machine-parseable.

---

## Completion Checklist

Present this checklist to the user before finishing. Every box must be checked.

```
## Discovery Completion Checklist

- [ ] Scoping Summary read (target and boundaries confirmed)
- [ ] Scan commands recommended; executed via consent-based CLI run or user-provided results
- [ ] Service and port scan results parsed
- [ ] Vulnerability scan results parsed (or confirmed no vuln scanner used)
- [ ] All exposures classified with type and raw severity
- [ ] Exposure Registry updated in asset file (reports/assets/)
- [ ] Unexpected services handled (included, excluded, or backtracked)
- [ ] Every probed service recorded with `ctem-ledger.py scope --key <serviceKey> --in-scope yes --state open|closed|filtered --probe-ref <.ctem/evidence ref>` before the snapshot (coverage only counts services with a scope state and probe reference)
- [ ] `ctem-ledger.py snapshot --phase Discovery` succeeded: the scope inventory (including every Scoping In-Scope Service) has source-reference coverage or a user-approved accepted gap, with no filler rows. This is Discovery's **coverage** gate only: rows left `untested` are the normal, expected handoff state and do not block completion — Discovery is never required to resolve what it starts.
- [ ] Discovery Summary written to ctem-state.md
```

Once all items are satisfied:

1. Update `ctem-state.md`: set the Discovery row in **Phase Status** to `completed` and fill the `Key Findings Summary` and `Last Updated` columns.
2. Append a Transition Log entry.
3. Inform the user that Discovery is complete and they can proceed to Phase 3.

Example closing message:
> **Discovery 完成。** 共發現 N 項暴露（critical: X, high: X, medium: X, low: X, info: X）。Exposure Registry 與 Discovery Summary 已寫入。準備好後可進入 Phase 3 — Prioritization。
> 請輸入 `/ctem-flow Phase complete, next step?` 進行階段轉換。

---

## References (load on demand)

| File | Load when | Priority |
|------|-----------|----------|
| [tool-commands.md](./references/tool-commands.md) | Step 0 — recommending scan commands to the user | Read at start of Step 0 |
| [nmap-parsing.md](./references/nmap-parsing.md) | Step 1 or Step 2 — user provides nmap output to parse | Read when nmap output is received |
| [nuclei-parsing.md](./references/nuclei-parsing.md) | Step 2 — user provides Nuclei output to parse | Read when Nuclei output is received |
| [ctem-state-protocol.instructions.md](../../instructions/ctem-state-protocol.instructions.md) § Observation–Hypothesis Ledger | **MUST read before Step 2.5** — defines the ledger via its JSON schema and helper CLI | Required before Step 2.5 |
| [ctem-tool-execution-protocol.instructions.md](../../instructions/ctem-tool-execution-protocol.instructions.md) | Step 0 — before offering to execute scan commands directly | Read when offering autonomous execution |
