---
description: "CTEM tool execution & consent protocol. Use when: a Discovery, Validation, or Mobilization skill is about to run a scan, exploitation/PoC, credential-testing, or fix-verification command directly against the target via the CLI, rather than asking the user to run it and paste back results. Read on demand — do NOT preload."
---

# CTEM Tool Execution & Consent Protocol

CTEM agents execute commands against the target themselves with the shell tool — in Copilot CLI and in VS Code Agent mode / the `ctem-flow` custom agent (Session Target: Copilot) — instead of instructing the user to run them and paste back results. Execution is the default; it does not bypass user control — every command class defined below has an explicit consent gate, and the disclosure before that gate must be understandable by someone who is **not** a security professional.

This protocol is referenced by `ctem-2-discovery/SKILL.md`, `ctem-4-validation/SKILL.md`, and `ctem-5-mobilization/SKILL.md`. A user can decline a command or withdraw autonomous execution at any point; only then does the skill hand commands to the user and accept pasted results. VS Code Ask and Plan agents have no shell tool and cannot run this protocol at all: the agent stops and tells the user to switch to `ctem-flow` / Agent, rather than falling back to copy-and-paste. In VS Code keep Permissions on **Manual**: the hook's `ask` is the consent surface, and an auto-approve level may skip it (see `.ctem/hooks/README.md`).

## Command Classes

| Class | Definition | Examples (illustrative, not exhaustive) | Consent model |
|-------|-----------|------------------------------------------|----------------|
| **Scan-class** | Read-only reconnaissance: service/version detection, banner grabbing, template-based vulnerability scanning, passive enumeration. Does not attempt authentication, does not send payloads designed to alter state. | `nmap -sV`, `nmap --script vuln` (detection scripts), `nuclei` template scans, directory enumeration (read-only), passive header checks | **Batch consent per phase** — see below |
| **Attack-class** | Anything that attempts to gain access, alter state, or could plausibly trigger a defensive control (lockout, alert, rate-limit): credential guessing/brute-force, exploit/PoC execution, active injection, file write/upload, any command in Validation's exploitation loop or Mobilization's fix-verification that interacts with the target beyond passive observation. | `hydra`, `sqlmap` with tamper/exploit options, PoC exploit scripts, login attempts with guessed credentials, `curl`/`nc` sequences that submit payloads or attempt write access | **Individual consent every time** — see below |

When a command's class is ambiguous or mixed (e.g. it combines a read-only check with a step that could alter state, or its behavior depends on target response in a way that cannot be predicted in advance), treat it as attack-class in full — the more conservative consent model. There is no partial or split classification: a command is either entirely scan-class or entirely attack-class.

## Plain-Language Disclosure (required before every consent request)

Before requesting consent — whether batch or individual — present exactly four parts, written for someone with no security background. Do not substitute technical jargon for any of the four parts; the command itself may still be shown verbatim alongside the disclosure, but the disclosure must stand on its own.

1. **要做什麼 / What**: one plain sentence describing the action in terms of what it does to the target, not what the command syntax is. Example pattern: "對目標的 <服務> 嘗試 <動作>" (e.g., "attempt to log in to the target's management service using a commonly-known default account").
2. **為什麼 / Why**: one plain sentence stating what question this answers. Example pattern: "確認 <服務> 是否 <問題>" (e.g., "to confirm whether this service accepts that account without a real password").
3. **可能風險 / Possible risk**: a plain, honest statement of side effects appropriate to the actual command — e.g., "this only reads information and does not change or delete anything on the target," or "repeated login attempts may lock the account or appear as suspicious activity in the target's own logs/alerts." Never state "no risk" for an attack-class command.
4. **預期結果 / Expected result**: what a success vs. a failure/no-finding outcome would mean in plain terms, e.g., "if it succeeds, this service allows unauthorized access and should be treated as a real exposure; if it fails, this particular path is not a problem."

## Consent Models

### Batch consent (scan-class)

1. At the start of a phase (e.g., Discovery Step 0, or Validation's initial planning), assemble the **full list** of scan-class commands the agent intends to run this phase.
2. Present the list with one shared four-part disclosure covering the batch as a whole (what/why/risk/expected result stated at the level of "this batch of read-only scans," not repeated per command) plus the verbatim command list.
3. On a single consent ("yes, run these" / "approved"), execute all listed commands autonomously, in sequence, and auto-parse each result using the skill's existing parsing references — do not re-prompt per command.
4. **What the hooks enforce**: the hooks remember one grant per phase per L2 category (for example "port/service scans"), not one grant per listed command. Once the user approves one L2 command in a phase, other L2 commands of the same category in that phase run without another hook prompt. The batch list and its disclosure are therefore the real consent surface: keep every command inside the disclosed batch, and if the agent needs a scan-class command **not** in the originally disclosed batch, stop and present that command's own full four-part disclosure and obtain fresh consent in the conversation before running it, even though the hook will not ask again. There is no shortened or one-line form.
5. The user may decline the batch; the skill then falls back to recommending the commands and waiting for pasted results, per the skill's existing Step 0 behavior.
6. **Batch consent is scoped to exactly one phase and one invocation of this procedure.** The hook's grant is keyed by phase and L2 category, so it never carries over to another phase, even when that phase runs immediately afterward in the same session, and it never carries over to a re-run of the same phase after a backtrack. Each phase that wants to batch-execute scan-class commands must independently obtain its own batch consent by repeating steps 1–3 above, with no reference to or reuse of a consent obtained elsewhere. If `ctem-state.md` is missing, the phase cannot be determined and no batch grant should be assumed: ask for each command individually.

### Individual consent (attack-class)

1. Every attack-class command gets its own full four-part disclosure, immediately before that specific command — even if an attack-class command of the same type was approved earlier in the same session.
2. Wait for explicit consent for that specific command before executing it.
3. Execute, capture the output, and feed it to the skill's normal parsing step (e.g., VPM in Validation) exactly as if the user had pasted it.
4. If the user declines a specific attack-class command, the hook records the decline as a `denied` consent event in its telemetry. Mark the corresponding Observation–Hypothesis Ledger row (if any) `not-executed` with `python3 scripts/ctem-ledger.py update-status --id <H-NNN> --status not-executed --reason "<what was declined and why>"`; the helper sets the row's `consentRef` (`kind: denied`, `id` = the toolCallId of that event) by finding the declined command bound to the row's `serviceKey` or Hyp ID, and refuses if none exists. Never use `inconclusive`, which is reserved for an attempt that actually ran and gave no clear result. If the declined command corresponds to a VTT task or remediation-verification step with no ledger row of its own, mark that task/step `not-applicable` and cite the declined command, and offer the manual paste-results path as an alternative.

## Execution & Evidence Logging

- Consent is recorded by the hooks, not typed by the agent: every approved or denied command is a telemetry event keyed by its toolCallId, which is what a ledger row's `consentRef` (`kind` `approved`, `denied` or `accepted-gap`) points to. The agent records the command itself and a timestamp in its evidence file under `.ctem/evidence/`; there is no separate Markdown consent log to maintain.
- This record feeds the skill's existing evidence/documentation mechanisms (e.g., Validation's Evidence Documentation Standard, and any ledger row's `sourceRef` or `evidenceRefs` that cite it as `.ctem/evidence/<path>#L<start>-<end>`) — it is additive, not a separate logging system.
- Autonomous execution does not change how results are classified or scored; the skill's normal parsing, classification, and scoring rules apply identically regardless of whether the user or the agent ran the command.

## Withdrawing Consent

The user may revoke autonomous execution at any time (e.g., "stop running things yourself, just tell me what to run"). From that point in the session, the skill reverts to presenting commands and waiting for pasted results, for both command classes, until the user re-enables autonomous execution.
