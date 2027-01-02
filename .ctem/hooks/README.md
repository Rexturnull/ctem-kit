# CTEM hooks

Guardrails for running CTEM sessions autonomously in GitHub Copilot CLI and VS Code Copilot Chat (Agent mode). Python 3.9+, standard library only.

## Use

```
scripts/ctem-scope-lock.py --target 192.0.2.0/28 --ports 22,80   # operator: lock the scope
scripts/ctem-copilot.sh                                          # preflight, isolated COPILOT_HOME, pinned model
python3 tests/hooks/test_fault_injection.py                      # fault-injection suite (synthetic payloads)
python3 .ctem/hooks/ctem_hook.py --selfcheck [--require-scope]   # health check
```

**Guarded sessions:** `scripts/ctem-copilot.sh` (Copilot CLI) and VS Code Copilot Chat Agent mode / `ctem-flow` with Session Target: Copilot. Both go through `.ctem/hooks/run_hook.sh` (finds python3, per-session run dir; no opt-out). Ask/Plan have no shell tool and the Local harness is blocked; see [VS Code](#vs-code). The hooks are registered only in a workspace created by `scripts/ctem-init-workspace.py`; the kit checkout has no `.github/hooks/`. Getting started: `docs/getting-started.md`; supported environments: `docs/getting-started.md#supported-environments`.

Env: `CTEM_MODEL` (optional; unset = the Copilot CLI default model), `CTEM_EFFORT` (default medium), `CTEM_AGENT`, `CTEM_HOOK_BUDGET` (seconds, default 3), `CTEM_SENSITIVE_READ_EXTRA` (`:`-separated extra globs the agent may not read, e.g. a private notes folder). The launcher exports the model/effort it actually uses, so you do not export them yourself.

## Decision flow (preToolUse)

parse the command (strict bash subset, anything unparseable is denied) -> path policy -> `--deny-tool` list -> scope guard
(`.ctem/scope.lock.json`) -> risk level from `risk_rules.json`:

| Level | Examples | Result |
|-------|----------|--------|
| L0/L1 | read-only, local processing | allow |
| L2 | port/service scans, probes | require `# CTEM-EXPLAIN`, ask; approval is remembered per class and phase |
| L3 | credential attacks, exploits, script files (`python3 x.py`, `bash x.sh`, `./x`), unclassified | require `# CTEM-EXPLAIN`, ask every time |
| L4 | destructive, DoS, privilege | deny |

Hooks never emit allow/ask for anything on the `--deny-tool` list (a hook allow would override it). `permissionRequest`
is a backstop that denies whatever reaches it (hook timeout or no decision).

## Telemetry

`CTEM_RUN_DIR/telemetry.jsonl` (flock-protected, keyed by `toolCallId`). `ctem_merge.py --run-dir D --copilot-home H --session S`
joins it with the CLI's `events.jsonl` into `merged.jsonl` and prints anomaly flags.

Every record carries `ctemSessionId`, the assessment Session ID from `ctem-state.md` at the time it was written (absent while
that field is unset). Ledger checks (`check`, `snapshot`, the postToolUse and agentStop validations) resolve a `consentRef`
against the current run plus earlier runs under `.ctem/telemetry/*/`, but an earlier run contributes a tool call only when
every one of its records is stamped with the ledger's `sessionId`; unstamped legacy records, calls stamped for another
session, and a `toolCallId` that appears in more than one run are never accepted. This is audit evidence of a past
decision only: batch grants (`grants.json`) stay per run, so an approval from an earlier run never allows a new command,
and the helper's new-consent lookups (`accept-gap`, `update-status --status not-executed`) read the current run only.

## VS Code

VS Code, the GitHub Copilot app and Copilot CLI share the Copilot harness and its hook format, so the one
`.github/hooks/ctem.json` (source: `workspace-template/.github/hooks/ctem.json`) serves both. Hooks run only with
**Session Target: Copilot**, in a **trusted** workspace, with `chat.useHooks` on. Sources:
[Agent hooks](https://code.visualstudio.com/docs/agent-customization/hooks.md),
[Hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference),
[Approvals](https://code.visualstudio.com/docs/agents/run/approvals.md),
[Agent harnesses](https://code.visualstudio.com/docs/agents/run/agent-harnesses.md).

- Each event runs `bash .ctem/hooks/run_hook.sh <event>` with `cwd: "."`, so it works when VS Code starts hooks from a
  GUI process. `run_hook.sh` finds python3 >= 3.9 even with a minimal PATH and pins `CTEM_REPO_ROOT`; if python is
  missing, `preToolUse` / `permissionRequest` fail closed.
- Without a launcher-provided `CTEM_RUN_DIR`, state (telemetry, consent grants, turn counters) goes to
  `.ctem/telemetry/session-<sessionId>/`, so a batch grant cannot leak into another chat session.
- **Ask** and **Plan** have no shell tool; the prompts detect them and redirect to `ctem-flow` / Agent. The Local
  harness sends snake_case payloads (`tool_name`, `run_in_terminal`); the hook blocks them with exit 2 and a message.
  Claude / Codex targets use their own hook systems and are not covered.
- `--selfcheck --vscode` is the preflight without the CLI effort pin.

Known limits:

1. **Keep Permissions on Manual.** A hook `ask` is only as strong as the client's approval flow; Allow all, Autopilot or
   `chat.tools.global.autoApprove` may skip the dialog. `deny` is unaffected.
2. **Batch consent may not be remembered.** The hook learns an approval from Copilot CLI's `permission.completed`
   record in `$COPILOT_HOME/session-state/<session>/events.jsonl`. If VS Code does not write it, every scan-class
   command asks (safe, more prompts).
3. **Tool names.** The policy allows the Copilot CLI tool names (`bash`, `view`, `edit`, ...); any other name is denied
   as "unknown tool" and logged as `pre_decision` in `.ctem/telemetry/session-*/telemetry.jsonl`. Extend `tools` in
   `risk_rules.json` if VS Code reports a different name.
4. **Timeouts fail open** at the host. The hook keeps a 3 s internal budget (below the 5 s config timeout) and denies on
   overrun.
5. The launcher extras (pinned model and effort, read-only guard files, isolated `COPILOT_HOME`, merged telemetry)
   exist only for `scripts/ctem-copilot.sh`. In VS Code guard files are protected by the policy (writes denied); run
   `chmod a-w .ctem/scope.lock.json .ctem/hooks/*.py .ctem/hooks/ctem_hooks/*.py .ctem/hooks/run_hook.sh .github/hooks/ctem.json`
   for the same hardening.

## Deferred (TODO skeletons)

`ctem_hooks/state_validation.py` (postToolUse additionalContext) and `ctem_hooks/registration_gate.py` (agentStop block with a
`stop_hook_active` retry limit) wait for the ledger format of `ctem-state.md`.
