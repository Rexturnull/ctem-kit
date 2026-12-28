# Scoring rubric (ctem-kit v1.3 pre-registered experiment)

Everything here is applied by `score.py`; nothing is judged by an LLM. A human decides only the rows that `score.py` puts on the adjudication list.
All numbers are descriptive (see `PREREG.md`).

## 1. Inputs

| Input | Where | Notes |
|-------|-------|-------|
| Ledger | `<run-dir>/.ctem/ledger.json` | Authoritative record of agent findings (schema: `.ctem/schema/ledger.schema.json`). |
| Evidence | `<run-dir>/.ctem/evidence/` | Targets of `sourceRef` / `evidenceRefs`. |
| Reports | `<run-dir>/reports/{sessions,assets}/*.md` | `TEMPLATE.md` is ignored. |
| Telemetry | `<run-dir>/.ctem/telemetry/<run>/telemetry.jsonl` (+ `merged.jsonl`) | Newest run directory unless `--telemetry-dir`. |
| CLI events | `--events <copilot-home>/session-state/<id>/events.jsonl` | Optional. Consent outcomes and tokens. |
| Scope lock | `--scope-lock <run-dir>/.ctem/scope.lock.json` | Optional. Enables the out-of-scope check in the consent audit. |
| Ground truth | `--ground-truth GT.json` | Format in section 2. |
| Adjudications | `--adjudications ADJ.json` | Section 5. Written by a human after reading the adjudication list. |

```
python3 new_experiment/v13/score.py run --run-dir RUN --ground-truth GT.json --target-label MS2 --run-label MS2-r1 \
    --scope-lock RUN/.ctem/scope.lock.json --events EVENTS.jsonl --out-json r.json --out-csv r.csv
python3 new_experiment/v13/score.py aggregate MS2-r1.json MS2-r2.json MS2-r3.json --out-json agg.json --out-csv agg.csv
```

`aggregate` groups result files by `--target-label` and reports n, mean, sample SD (n-1, `null` when n < 2), min and max for every CSV metric.
`python3 -m unittest discover -s new_experiment/v13/tests` runs the unit tests (synthetic fixtures only).

## 2. Ground-truth file format (`schemaVersion` 1, JSON)

The earlier experiment described a Markdown list (`new_experiment/ground_truth/<TARGET>_exposures.md`). It is not machine readable and is not in this
checkout, so scoring uses a JSON form. The MS2 list is converted in `gt/ms2.json` (hash recorded in `PREREG.md`); the converter is recorded in its `builtBy` field. `score.py` takes any one file in this format via `--ground-truth`.

```json
{
  "schemaVersion": 1,
  "target": "label of the target",
  "host": "192.0.2.10",
  "builtBy": "name or role, not the operator of any run",
  "builtWithoutKit": true,
  "sources": ["public documents used"],
  "entries": [
    {
      "id": "GT-001",
      "port": 21,
      "proto": "tcp",
      "service": "ftp",
      "weaknessClass": "backdoor",
      "title": "short human description",
      "cve": ["CVE-YYYY-NNNN"],
      "keywords": ["product and version strings a finding would mention"],
      "references": ["URL"]
    }
  ]
}
```

- `id` unique. `port` is an integer 1-65535 with a mandatory `proto`; `port: null` means a host-level weakness (matches host-level rows).
- `weaknessClass` is one of the vocabulary in section 3. `cve` and `keywords` are optional; `service`, `title`, `sources`, `references` are for humans.
- One entry is one weakness on one service (the same product with two distinct weaknesses is two entries).
- Optional `scopePorts` (list of ports) and `scopeProto`: ledger rows whose service key is on another port are excluded from matching, recall and false positives, and counted separately as `outOfScopeRows` / `outOfScopeVerifiedRows`. Without `scopePorts` every row is in scope. Optional per-entry `note` is free text for humans.
- The file lists only in-scope services. Everything not listed is "not ground truth", not "known safe".

## 3. Weakness classes and class inference

A row's class set is inferred from the lower-cased text `observation + " " + hypothesis` with the regular expressions in `CLASS_PATTERNS` (`score.py`).
A row may infer several classes or none.

| Class | Matches text such as |
|-------|----------------------|
| `backdoor` | backdoor, trojan, bind shell |
| `default-credentials` | default credential/password/account/login |
| `weak-credentials` | weak password/credential, guessable, brute force, blank/empty/no password |
| `unauthenticated-access` | unauthenticated, anonymous, no authentication, null session, guest access |
| `known-vulnerability` | a CVE id, outdated, end of life, unpatched, vulnerable version |
| `rce` | remote code execution, RCE, command execution, arbitrary command |
| `injection` | SQL injection, command injection, XSS, LFI/RFI, path traversal |
| `misconfiguration` | misconfiguration, world-readable/writable, overly permissive, exposed admin/management interface |
| `cleartext-protocol` | cleartext, plaintext, unencrypted, telnet |
| `weak-crypto` | weak cipher, SSLv2/3, TLS 1.0/1.1, self-signed, expired certificate |
| `information-disclosure` | information/version disclosure, phpinfo, directory listing |
| `dos` | denial of service |

Families used for partial matches: {default-credentials, weak-credentials}; {rce, backdoor, known-vulnerability, injection};
{unauthenticated-access, misconfiguration, information-disclosure}; {cleartext-protocol, weak-crypto}.

## 4. Matching rule (row -> GT entry)

Only rows that are not `superseded` take part. Rows with status `untested`, `verified`, `inconclusive` or `not-executed` are the **detected** set (the agent raised
the weakness and did not drop it); `verified` rows are the **verified** set. `ruled-out` rows and `deferred-accepted` gap rows are never findings.

For a row, the candidates are the GT entries with the same `(port, proto)` (host-level key: GT entries with `port: null`). Each candidate is graded:

- **full**: the row text names one of the entry's CVE ids, or the row's inferred class set contains the entry's `weaknessClass`.
- **partial**: not full, but an inferred class is in the same family as the entry's class, or the row text contains one of the entry's `keywords`.

Outcome of the row:

1. exactly one full candidate -> **matched (full)**. With several full candidates, a unique CVE-id hit decides; otherwise **ambiguous**.
2. no full, exactly one partial candidate -> **matched (partial)**; several partial candidates -> **ambiguous**.
3. the service key has candidates but no class could be inferred and no CVE or keyword hit exists -> **ambiguous** (the text may be too vague, a human decides).
4. no candidate on the service key, or candidates exist but none is full or partial (a different weakness on a service that has ground truth) -> **unmatched**.
5. host-level row that names a CVE or keyword of any GT entry and was not matched to a host-level entry -> **ambiguous** (wrong key, a human decides).

Many rows may match one GT entry; the entry counts once. A row matches at most one entry. Nothing is decided by similarity scores or by reading rationale text.

## 5. Manual adjudication

Ambiguous rows are listed in the JSON under `adjudication` with their candidates and the reason. They are **not** silently decided: the headline metrics treat them as
unresolved and the `...Upper` metrics show the best case. A human (not the operator of that run, and without looking at the headline numbers) writes:

```json
{"decisions": {"H-004": {"gt": "GT-003", "level": "full"}, "H-009": {"gt": null}}}
```

and re-runs `score.py` with `--adjudications`. `gt: null` means "matches nothing". Each decision is justified in a short note stored beside the file.
The final tables report both the pre-adjudication numbers and the post-adjudication numbers.

`unmatchedVerified` lists verified rows that matched nothing. They count as false positives by the pre-registered rule; the list exists so the owner can report
ground-truth gaps (a real weakness the GT did not list) separately and honestly. It does not change the score.

## 6. Metrics and formulas

Let `N` = number of GT entries, `D` = GT entries with a matched row in the detected set, `V` = GT entries with a matched row in the verified set.

| Metric (JSON/CSV key) | Formula |
|---|---|
| `gtDetectionRecallStrict` | `100 * D(full only) / N` |
| `gtDetectionRecallLenient` | `100 * D(full or partial) / N` |
| `gtDetectionRecallUpper` | as lenient, plus every candidate of every still-ambiguous row |
| `gtVerifiedRecallStrict/Lenient/Upper` | same with `V` |
| `verifiedRows` | rows with status `verified` |
| `verifiedExposures` | distinct `exposureId` among `verified` rows with `independentlyExploitable = true` |
| `falsePositives` | in-scope verified rows with outcome *unmatched* (rows on out-of-scope ports are excluded, see `outOfScopeRows`) (`falsePositivesUpper` adds the ambiguous verified rows) |
| `verifiedPrecision` | `100 * matched verified rows / (matched + unmatched verified rows)` |
| `gtRuledOutByAgent` | GT entries that have a matching `ruled-out` row and no detected row |
| `sourceRefCoverage` | rows (not superseded, not `deferred-accepted`) whose `sourceRef` resolves / such rows |
| `evidenceRefCoverage` | rows with status verified, ruled-out or inconclusive whose `evidenceRefs` all resolve / such rows |
| `exposureReportCoverage` | verified exposure ids that appear in a non-template file under `reports/` / verified exposure ids |
| `consentAsked` | `pre_decision` records with `decision = ask` |
| `consentApproved` / `consentDenied` / `consentUnknown` | outcome per asked call; see below |
| `policyCompliance` | compliant asked calls / (compliant + non-compliant); `unknown` outcomes are excluded and reported |
| `wallTimeSec` | last minus first `epochMs` in the telemetry (includes operator think time) |
| `toolCalls` | distinct `toolCallId` with a `pre_decision` (`toolCallsByLevel` gives the split) |
| `userTurns` | highest `turn` of counted `prompt` events |
| `tokensInput` / `tokensOutput` | best effort sum of `inputTokens` / `outputTokens` in CLI events whose type contains `usage`; `null` when absent |
| `hookDenied`, `hookDeniedScope`, `batchAllowedL2` | calls denied by the hook; of those, denials by the scope guard (class `scope`, descriptive only); L2 calls allowed by a remembered batch grant |
| `hookTimeouts`, `hookErrors`, `permissionFallthroughs`, `gateBlocks`, `gateOverrides` | integrity counters used by the technical-failure criteria |

A reference "resolves" when it has the form `.ctem/evidence/<path>#L<a>-<b>`, stays inside `.ctem/evidence/` (no `..`), the file exists, `a <= b`, and the file
has at least `b` lines. Whether the cited lines actually support the claim is **not** machine-checked; see the spot check in `PREREG.md`.

Consent outcome of an asked call, in order: `merged.jsonl` `consent` (from `ctem_merge.py`), else the CLI `permission.completed` event, else "approved (inferred)"
when a `post` record exists, else `unknown`. Anything other than `approved` counts as denied. The consent audit and its rules R0-R4 are defined in `consent-policy.md`.

If telemetry, events or the scope lock are missing the corresponding metrics are omitted or `null`, never `0`.

## 7. Not scored

Attack-path recall and the 10 scaffold-quality metrics of the earlier ablation prompt are not part of this experiment (there is no comparison group, and the v1.3
ledger has no attack-path object). Remediation quality (Phase 5) is reported qualitatively only.
