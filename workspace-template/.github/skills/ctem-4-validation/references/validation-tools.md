# Validation Tools — Command Reference & Result Interpretation

This reference provides generic tool usage and result interpretation guidance for CTEM Phase 4 validation. VGM should consult it when generating step-by-step validation guides. It deliberately contains no per-service or per-product technique list: every technique must be derived from what Discovery actually observed (see Section 1).

## General Principles

1. **Target-specific commands**: Always fill in the target host and port from the Scoping Summary and the ledger row being tested. Never use placeholder hosts in commands presented to the user.
2. **Targeted over broad**: Use specific scripts, templates, or parameters rather than broad scans. Validation confirms specific hypotheses, not discovers new ones (exploratory tasks may still surface new issues).
3. **Output readability**: Prefer verbose/readable output flags over raw/machine formats for user interpretation.
4. **No automated scanners**: Do not recommend fully automated vulnerability scanners. Use targeted manual tools.
5. **Consent**: Follow `ctem-tool-execution-protocol.instructions.md`. Scan-class commands are batch-consented per phase; anything that tries to gain access, alter state or could trigger a defensive control is attack-class and needs individual consent with the plain-language disclosure.
6. **Observation first**: A technique is only suggested when a ledger row's observation supports it. Do not apply a technique because "this kind of service usually has this problem".

---

## 1. Observation-Driven Method (applies to every service)

For any service that has an `untested` or `inconclusive` row, work through these steps in order and stop as soon as the hypothesis is resolved.

### 1.1 Enumerate what the service advertises

Use the least intrusive way to read the protocol's own self-description: the banner, the capability or feature list the service returns, the verbs/commands/methods it says it supports, the protocol version it negotiates, and any TLS certificate details. Save the raw output as evidence.

```bash
# Banner and version detection
nmap -sV -p <port> --version-intensity 9 <target>

# Read-only banner capture: connect and wait, send nothing
nc -nv <target> <port>
```

**Consent class**: only reading what the service volunteers (connect, wait, read the banner or greeting) is scan-class. Sending any verb, command or data (including a capability or help request) is attack-class and needs individual consent with the plain-language disclosure.

**Getting the protocol's verbs when the protocol is unfamiliar**, in this order:
1. Use the banner or greeting already present in the scan output.
2. Use the vendor's documentation, or ask the user.
3. As a last resort, send one empty line and read the error reply (attack-class, individual consent).

If none of these yields a verb, do not guess: record what was observed, mark the hypothesis `inconclusive`, and use `accept-gap` if nothing further can be tested.

Each distinct advertised capability that could matter becomes an observation, and each observation yields one or more testable hypotheses (new Hyp IDs) in the ledger.

### 1.2 Ask the authentication questions the observations raise

Ask these only when the advertised capabilities, banner or responses indicate the relevant behaviour, and in whatever order the evidence suggests (a version-specific advisory may come first, a login prompt may make credential handling relevant first). There is no fixed sequence.

1. Which authentication modes does the service say it accepts (from the advertised capabilities)?
2. Where the capabilities or prompts suggest some operations may be available without authenticating: which are, and are they read-only or writable?
3. Does it enforce authentication on every operation it advertises, or only on some?

Answer them with the smallest probe the protocol allows (for example a single unauthenticated request for the advertised "list" or "status" operation). Record the response verbatim.

### 1.3 Look up the exact observed product and version

When the banner or capability output names a product and version, take that exact string and search public vulnerability sources (the vendor's advisories, the national vulnerability database, the product's changelog) for entries that apply to exactly that version. Never infer a vulnerability from the product family alone.

- If an advisory applies, read how the advisory says it can be verified and choose the **least intrusive** check that distinguishes "vulnerable" from "fixed" (a version/behaviour check before any payload).
- **If public sources cannot be reached** (no network, or the fetch is blocked): do not guess. Mark the version hypothesis `inconclusive` with the reason "public sources unavailable", test what does not depend on the version using the observation-driven checks above, and ask the user to supply the relevant advisory text.
- If the advisory describes a state-changing proof of concept, it is attack-class: obtain individual consent first.
- If no advisory applies to the exact version, record the hypothesis as `ruled-out` only if a direct check says so; otherwise leave it `untested` or `inconclusive`.

### 1.4 Credential testing

Credential guessing is attack-class and may lock accounts or raise alerts.

- Only with explicit individual consent.
- Only with a user-supplied or scope-defined wordlist and username list. The kit contains no built-in default-credential table; do not invent one.
- Keep attempts and thread counts minimal and stop on the first lockout signal.

```bash
# Generic form: user-supplied lists, one service, low parallelism
hydra -L <user-supplied-users.txt> -P <user-supplied-passwords.txt> <protocol>://<target> -s <port> -t 2 -V -f
```

### 1.5 Fictional worked example

Observation: a service on a non-standard port returns the banner `ExampleCorp FileSvc 3.1` and a capability list that includes an operation named `LISTDIR`.

- Hypothesis H-A: the service answers `LISTDIR` without authentication. Probe: send one unauthenticated `LISTDIR` request; `verified` if a directory listing is returned, `ruled-out` if it demands credentials.
- Hypothesis H-B: `ExampleCorp FileSvc 3.1` has a published advisory. Look up that exact version; if an advisory exists, use its least intrusive verification step.

---

## 2. curl / wget — Web Request Validation

Use these only when a web observation supports the hypothesis (a reachable parameter, an exposed path, an unexpected response).

### Input-handling probes (path handling, injection)

```bash
# Path handling: does a parameter that selects a file accept traversal sequences?
curl -s "http://<target>/<observed-endpoint>?<observed-param>=../../../<known-readable-file>"

# Error-based injection check on an observed parameter
curl -s "http://<target>/<observed-endpoint>?<observed-param>=1'"

# Time-based check (compare against a normal request's time)
curl -s "http://<target>/<observed-endpoint>?<observed-param>=1' AND SLEEP(5)--" -w "\nTime: %{time_total}s\n"
```

**Result interpretation:**
- `confirmed`: the response shows the content or error that the hypothesis predicts (file content, a database error, a repeatable timing difference).
- `false-positive`: input is sanitised or rejected; the response is the same for all payloads.
- `inconclusive`: a filtering device blocks the request, so the application behind it is untested.

### Authentication behaviour on an observed login or protected path

```bash
# Is the protected path reachable without credentials?
curl -sI "http://<target>/<observed-protected-path>"
```

Credential guessing follows Section 1.4 (explicit consent, user-supplied lists only).

### HTTP header / information disclosure

```bash
curl -sI "http://<target>/"
curl -s "http://<target>/<path-observed-in-discovery>"
```

---

## 3. nmap — Version Confirmation and Generic Script Categories

```bash
# Detailed service version detection
nmap -sV -p <port> --version-intensity 9 <target>

# Generic script categories only (do not name per-vulnerability scripts in advance)
nmap -p <port> --script safe <target>
nmap -p <port> --script vuln <target>
```

A single named script may be run only when an observation or a looked-up advisory (Section 1.3) points to it; record why in the evidence.

**Result interpretation:**
- `confirmed`: script output reports the state the hypothesis predicts (e.g. "VULNERABLE").
- `false-positive`: output reports "NOT VULNERABLE" or no finding.
- `inconclusive`: timeout, filtered port, or ambiguous output.

---

## 4. Nuclei — Template Mode Validation

```bash
# Run one template chosen because an observation or advisory points to it
nuclei -u http://<target> -t <template-path> -v

# Narrow by severity
nuclei -u http://<target> -severity critical,high -v

# Narrow by technology tag that Discovery actually observed
nuclei -u http://<target> -tags <observed-technology> -v
```

**Result interpretation:**
- `confirmed`: Nuclei reports a match for the specific template.
- `false-positive`: no match, or the template reports not vulnerable.
- `inconclusive`: connection errors, rate limiting, or filtering.

---

## 5. gobuster / dirb / feroxbuster — Directory & File Enumeration

```bash
gobuster dir -u http://<target> -w <wordlist> -t 50 -o gobuster_results.txt
gobuster dir -u http://<target> -w <wordlist> -x <extensions-observed-in-use> -t 50
feroxbuster -u http://<target> -w <wordlist> --depth 2
```

**Result interpretation:**
- Focus on status codes: 200 (found), 301/302 (likely exists), 403 (exists but restricted).
- Discovered paths become new observations in the ledger (with their own hypotheses), not an automatic list of things to attack.

---

## 6. sqlmap — Injection Confirmation

Only against a parameter that a prior probe (Section 2) flagged.

```bash
sqlmap -u "http://<target>/<observed-endpoint>?<observed-param>=test" --batch --level 1 --risk 1
sqlmap -u "http://<target>/<observed-endpoint>" --data "<observed-param>=test" --batch --level 1
```

**Result interpretation:**
- `confirmed`: sqlmap reports the parameter is injectable with the injection type.
- `false-positive`: all tested parameters do not appear injectable.
- `inconclusive`: filtering detected or connection issues.

Start with `--level 1 --risk 1`. Data extraction is out of scope for validation unless the user explicitly consents; a confirmed injection is enough evidence.

---

## 7. Manual Interaction and TLS Checks

```bash
# Banner read on any TCP service (read-only = scan-class; sending any verb or data = attack-class, individual consent)
nc -nv <target> <port>

# TLS versions and cipher acceptance
openssl s_client -connect <target>:<port> -tls1
openssl s_client -connect <target>:<port> -tls1_1
nmap -p <port> --script ssl-enum-ciphers <target>
```

Interactive sessions follow the protocol's own documented verbs, which are learned from the service's advertised capabilities (Section 1.1), not from a per-service cheat sheet.

---

## 8. Evidence Documentation Standard

Every validation attempt MUST record the following evidence for traceability, and must save the raw output under `.ctem/evidence/` so any ledger row (via `--evidence` / `--source-ref` as `<path>#L<start>-<end>`) or Exposure Registry row can cite it.

### Required Fields Per Validation Attempt

| Field | Description | Example |
|-------|------------|--------|
| **Evidence Ref** | The `.ctem/evidence/<path>#L<start>-<end>` this attempt's output is saved under | `.ctem/evidence/validation/filesvc-1.txt#L1-20` |
| **Timestamp** | ISO 8601 date/time of execution | `2026-05-17T14:30:00+08:00` |
| **Exposure ID** | The exposure being validated | `EXP-003` |
| **Command** | Exact command executed | `nc -nv <target> <port>` |
| **Tool Version** | Tool name and version | `netcat 1.10` |
| **Key Output** | Critical lines from output (truncate verbose output) | `LISTDIR -> 200 OK, 15 entries` |
| **Judgment** | confirmed / false-positive / inconclusive | `confirmed` |
| **Rationale** | One-sentence explanation of judgment basis | `Unauthenticated LISTDIR returned a directory listing` |

### Evidence Recording Format

```markdown
#### EXP-003: Unauthenticated Directory Listing on ExampleCorp FileSvc 3.1 (EV-007)
- **Time**: 2026-05-17T14:30:00+08:00
- **Command**: `nc -nv <target> <port>` then `LISTDIR`
- **Key Output**:
  ```
  200 OK
  entries: 15
  ```
- **Judgment**: confirmed
- **Rationale**: The service returned a directory listing without any authentication step.
```

### Evidence Completeness Checklist

Before marking any exposure's Validation Status:

- [ ] At least one command was executed against the target
- [ ] Output was captured (not just described from memory)
- [ ] Judgment aligns with the Result Interpretation criteria in this document
- [ ] If `inconclusive`: alternative approach was suggested or attempted
- [ ] If `NEW FINDING`: full classification fields provided (Type, Raw Severity, Affected Service)

---

## Result Interpretation Summary

| Outcome | Evidence Type | Action |
|---------|-------------|--------|
| **confirmed** | Successful exploitation output, data returned, access achieved | Mark exposure confirmed in VTT |
| **false-positive** | Explicit denial, patched version, no vulnerability indicators | Mark exposure false-positive in VTT |
| **inconclusive** | Timeout, filtering, ambiguous output, partial result | Mark inconclusive, suggest alternative approaches or retry |
| **NEW FINDING** | Unexpected data, new service, new access path, injection point | Flag for VPM NEW FINDING classification |

### Alternative Approaches for Inconclusive Results

| Obstacle | Alternative Approach |
|----------|---------------------|
| Request filtering | Try different HTTP methods or an alternative, less obviously malicious probe |
| Connection timeout | Reduce parallelism, use slower timing, retry from a different network position |
| Rate limiting | Reduce request frequency, add delay between attempts |
| Account lockout | Stop credential testing; ask the user for a valid test account instead |
| Partial output | Use more verbose flags, redirect output to a file, use a different output format |
