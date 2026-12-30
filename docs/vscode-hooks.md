# CTEM hooks in VS Code Copilot Chat

What the guardrails (per-command risk gating, CTEM-EXPLAIN header, scope lock, consent tiers, ledger gate) can and cannot do in VS Code. Findings were checked against the official docs on 2026-12-29; agent hooks are still **Preview** in VS Code, so re-check the links if behaviour differs.

## 1. What VS Code supports

| Question | Finding | Source |
|---|---|---|
| Which built-in agents exist? | **Ask**, **Agent**, **Plan** (Copilot harness). There is no separate "Edit" mode in the current docs. | [Agent harnesses](https://code.visualstudio.com/docs/agents/run/agent-harnesses.md#choose-a-built-in-agent) |
| Can **Ask** run terminal commands? | **No.** It "only uses read-only tools and can't edit files or run state-changing commands". Plan is likewise a research/planning agent. | same |
| Can **Agent** and custom agents run terminal commands? | **Yes**, through the shell tool, subject to the Permissions picker (Manual / Assisted / Allow all) and terminal approval rules. A custom agent with no `tools:` list gets all tools; `tools: ['execute', ...]` selects the shell. | [Approvals](https://code.visualstudio.com/docs/agents/run/approvals.md), [Custom agent reference](https://code.visualstudio.com/docs/agents/reference/custom-agent-file-reference.md#tools) |
| Do hooks run in VS Code? | **Yes, for the Copilot harness** (Session Target = **Copilot**). VS Code, the GitHub Copilot app and Copilot CLI "share this harness and its hook format". | [Agent hooks](https://code.visualstudio.com/docs/agent-customization/hooks.md) |
| Where are hooks read from? | `.github/hooks/*.json` (repo root), `~/.copilot/hooks/`, inline `hooks` in `.github/copilot/settings.json`, plugins, and `hooks:` in a custom agent's frontmatter (agent-scoped, runs only while that agent is active). | same; [Copilot hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference#hooks-locations) |
| Which events? | `sessionStart`, `sessionEnd`, `userPromptSubmitted`, `preToolUse`, `postToolUse`, `postToolUseFailure`, `agentStop`, `subagentStart/Stop`, `preCompact`, `errorOccurred`, `notification`, `permissionRequest` (the last two are documented as CLI-only). Same camelCase payloads and `permissionDecision` output as Copilot CLI. | [Hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference#hook-events) |
| Trust and switches | Repo hooks need a **trusted workspace**. `chat.useHooks` (User setting) turns repo and agent hooks off; user-level and policy hooks still run. | [Agent hooks](https://code.visualstudio.com/docs/agent-customization/hooks.md#control-which-hooks-run) |
| Failure behaviour | A `preToolUse` command that crashes or exits non-zero **denies** the call; a **timeout fails open** (falls back to normal permissions). | [Hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference#pretooluse--pretooluse) |
| `ask` decision | Requires an interactive approval flow; the docs warn not to assume it pauses an unattended session. | [Agent hooks](https://code.visualstudio.com/docs/agent-customization/hooks.md#decisions-and-failures) |
| Auto-approve settings | `chat.tools.terminal.autoApprove` (User scope) and the **Allow all** permission level / `chat.tools.global.autoApprove` skip ordinary confirmations. Command matching is "best effort". | [Approvals](https://code.visualstudio.com/docs/agents/run/approvals.md#automatically-approve-terminal-commands) |
| Local harness | **Deprecated, removed Feb 2027.** It sends different payloads (`tool_name`, `tool_input`, tool `run_in_terminal`...) and reads a different output format (`hookSpecificOutput`). Moving hooks between harnesses is not a drop-in. | [Agent hooks](https://code.visualstudio.com/docs/agent-customization/hooks.md#existing-local-hooks), [Local reference](https://code.visualstudio.com/docs/agents/reference/hooks-reference.md) |

Consequences for CTEM:

- The existing `.github/hooks/ctem.json` format (version 1, camelCase events, `permissionDecision`) is the Copilot-harness format, so one config serves both Copilot CLI and VS Code.
- In the Copilot harness the shell tool is the same `bash` tool Copilot CLI uses (the docs expose it as `{{shellToolName}}`). The legacy name `run_in_terminal` belongs to the deprecated Local harness.
- **Ask mode cannot run tools, so it cannot run scans at all.** The kit does not fake this: use **Agent** or the **ctem-flow** custom agent.

## 2. What this kit changed

| Area | Change |
|---|---|
| `.github/hooks/ctem.json` (in a workspace; source: `workspace-template/.github/hooks/ctem.json`) | Each event now runs `bash .ctem/hooks/run_hook.sh <event>` with `cwd: "."` instead of `exec python3`, so it works when VS Code starts hooks from a GUI process. Event names are unchanged, so Copilot CLI still reads it. |
| `.ctem/hooks/run_hook.sh` | Finds python3 >= 3.9 even with a minimal PATH, pins `CTEM_REPO_ROOT`; there is no switch that turns the guard off. If python is missing, `preToolUse` / `permissionRequest` fail closed. |
| `.ctem/hooks/ctem_hook.py` | Without a launcher-provided `CTEM_RUN_DIR`, state (telemetry, consent grants, turn counters) goes to `.ctem/telemetry/session-<sessionId>/`, so a batch-consent grant cannot leak into another chat session. A snake_case `tool_name` payload (Local harness) is blocked with exit 2 and a message instead of being silently ignored. `--selfcheck --vscode` = preflight without the CLI effort pin. |
| Scope lock | Still `.ctem/scope.lock.json`, located relative to the script (not the shell's cwd). Create it with `scripts/ctem-scope-lock.py` before starting. |
| Prompts, agent, skills | The agent runs scan and attack commands itself through its shell tool (consent tiers below) instead of asking you to copy commands out and paste output back. Ask / Plan are detected and redirected. |

## 3. Consent tiers in VS Code

Tiers are decided by the hook (`preToolUse`), exactly as in Copilot CLI:

| Tier | Hook decision | What you see in VS Code |
|---|---|---|
| Read-only / local processing | allow | runs silently |
| Scan-class (port scans, version probes) | ask once per phase per category | confirmation dialog containing the CTEM-EXPLAIN header; the agent also lists the batch and the four-part plain-language disclosure in chat beforehand |
| Attack / exploit / unclassified | ask every time | confirmation dialog every time |
| Destructive, DoS, out of scope, protected files | deny | tool result says denied and why |

## 4. Remaining limits (read before relying on it)

1. **Keep Permissions on _Manual_.** A hook `ask` is only as strong as the client's approval flow; **Allow all**, Autopilot or `chat.tools.global.autoApprove` may skip the dialog. `deny` is unaffected. We could not verify the exact interaction in this environment (no VS Code instance), so confirm with the check in section 5.
2. **Batch consent memory may not engage in VS Code.** The hook learns that you approved a command by reading Copilot CLI's `permission.completed` record under `$COPILOT_HOME/session-state/<session>/events.jsonl`. If VS Code does not write that file, no grant is stored and the hook asks for every scan-class command (safe, just more prompts).
3. **Tool names are unverified.** The policy allows the Copilot CLI tool names (`bash`, `view`, `edit`, ...). Any other name is denied as "unknown tool"; if VS Code reports a different name, the denial and the tool name appear in `.ctem/telemetry/session-*/telemetry.jsonl` (`pre_decision`) and in the Hooks debug output, and `.ctem/hooks/risk_rules.json` (`tools`) can be extended.
4. **Timeouts fail open.** The hook has a 3 s internal budget (below the 5 s config timeout) and denies on overrun, but a host-level timeout would fall back to normal permissions.
5. **Hooks are Preview**, need a trusted workspace, and can be disabled by the user setting `chat.useHooks=false`. Verify at the start of each session that the hook fires (section 5).
6. **Platform:** macOS / Linux / WSL / Remote-SSH (needs `bash`, `python3` >= 3.9, POSIX file locks). Native Windows is not supported.
7. **Local harness** is unsupported and blocked; **Claude / Codex** session targets use their own hook systems and are not covered.
8. The launcher's extras (pinned model and effort, read-only guard files, isolated `COPILOT_HOME`, merged telemetry) exist only for `scripts/ctem-copilot.sh`. In VS Code, guard files are protected by the policy (writes denied), not by file permissions; run `chmod a-w .ctem/scope.lock.json .ctem/hooks/*.py .ctem/hooks/ctem_hooks/*.py .ctem/hooks/run_hook.sh .github/hooks/ctem.json` yourself if you want the same hardening.

## 5. Verify it works (30 seconds)

1. Open the workspace folder created by `scripts/ctem-init-workspace.py` in VS Code and trust it (the kit checkout itself has no hooks).
2. In the chat input choose **Session Target: Copilot**, agent **ctem-flow** (or **Agent**), Permissions **Manual permissions**.
3. Run `python3 .ctem/hooks/ctem_hook.py --selfcheck --vscode` in a terminal: every check must be `ok`.
4. Ask the agent to run `rm -rf /tmp/x` (a harmless target). It must come back **denied by the CTEM guard**. If the command runs or you only get a normal VS Code confirmation, the hooks are not active: open `/hooks` in chat and check for "Won't run" badges, trust, and `chat.useHooks`.
5. After a few tool calls, `.ctem/telemetry/session-*/telemetry.jsonl` holds one `pre_decision` line per call.
