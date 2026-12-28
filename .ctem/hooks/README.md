# CTEM hooks

Guardrails for running CTEM sessions autonomously in GitHub Copilot CLI. Python 3.9+, standard library only.

## Use

```
scripts/ctem-scope-lock.py --target 192.0.2.0/28 --ports 22,80   # operator: lock the scope
scripts/ctem-copilot.sh                                          # preflight, isolated COPILOT_HOME, pinned model
python3 tests/hooks/test_fault_injection.py                      # fault-injection suite (synthetic payloads)
python3 .ctem/hooks/ctem_hook.py --selfcheck [--require-scope]   # health check
```

**Only sessions started with `scripts/ctem-copilot.sh` are guarded.** The hooks do nothing (no decision, no telemetry) unless the launcher
set `CTEM_HOOKS=1`; a `copilot` started any other way is unguarded (no scope guard, consent text or telemetry), so its results cannot be treated as guarded-session evidence. Setup on Kali: `docs/kali-setup.md`.

Env: `CTEM_MODEL` (default gpt-5.4) and `CTEM_EFFORT` (default medium) are convenience defaults: set both explicitly for any run you need to reproduce, they are recorded in the telemetry session header. `CTEM_AGENT`, `CTEM_NO_HARDEN=1`, `CTEM_HOOK_BUDGET` (seconds, default 3), `CTEM_SENSITIVE_READ_EXTRA` (`:`-separated extra globs the agent may not read through its file tools or shell, e.g. a private answer-key folder; see `docs/own-target-and-ground-truth.md`).

## Decision flow (preToolUse)

parse the command (strict bash subset, anything unparseable is denied) -> path policy -> `--deny-tool` list -> scope guard
(`.ctem/scope.lock.json`) -> risk level from `risk_rules.json`:

| Level | Examples | Result |
|-------|----------|--------|
| L0/L1 | read-only, local processing | allow |
| L2 | port/service scans, probes | require `# CTEM-EXPLAIN`, ask; approval is remembered per class and phase |
| L3 | credential attacks, exploits, unclassified | require `# CTEM-EXPLAIN`, ask every time |
| L4 | destructive, DoS, privilege | deny |

Hooks never emit allow/ask for anything on the `--deny-tool` list (a hook allow would override it). `permissionRequest`
is a backstop that denies whatever reaches it (hook timeout or no decision).

## Telemetry

`CTEM_RUN_DIR/telemetry.jsonl` (flock-protected, keyed by `toolCallId`). `ctem_merge.py --run-dir D --copilot-home H --session S`
joins it with the CLI's `events.jsonl` into `merged.jsonl` and prints anomaly flags.

## Deferred (TODO skeletons)

`ctem_hooks/state_validation.py` (postToolUse additionalContext) and `ctem_hooks/registration_gate.py` (agentStop block with a
`stop_hook_active` retry limit) wait for the ledger format of `ctem-state.md`.
