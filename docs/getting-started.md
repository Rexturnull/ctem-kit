# Getting started with ctem-kit

ctem-kit runs the five-phase Gartner **CTEM** workflow (Scoping → Discovery → Prioritization → Validation → Mobilization)
inside GitHub Copilot. It is a set of Copilot skills, prompts, a custom agent and instructions, plus a small guard layer
for the Copilot CLI: command-review hooks, a scope lock, an observation–hypothesis ledger and a launcher.

> Only test targets you own or are explicitly authorized to assess. The hooks reduce accidents; they do not replace authorization.

## 1. Prerequisites

Run the kit in **GitHub Copilot CLI** (recommended) or **VS Code Copilot Chat in Agent mode**. Other chat tools and
modes are not supported.

| Need | Why |
|------|-----|
| A GitHub account with access to **GitHub Copilot** | Both ways of running the kit use Copilot. |
| **GitHub Copilot CLI** (`copilot`) | Recommended. Install: <https://github.com/github/copilot-cli#installation> |
| *or* **VS Code + GitHub Copilot Chat extension** | Use Agent mode or the `ctem-flow` agent. See [VS Code Copilot Chat](#vs-code-copilot-chat-agent-mode). |
| **Python 3.9+** (standard library only) | Hooks, ledger CLI, scope lock, launcher and tests. No `pip install` needed. |
| `git`, `bash` | Install and launcher. Linux or macOS; Windows via WSL. |
| Scanners such as `nmap`, `nuclei` (optional) | Used when you let the agent run scans, or when you run them yourself. Any tool can be used via the manual-entry path. |

See [Supported environments](#supported-environments).

## 2. Create a dedicated workspace

The kit checkout is the source. You work in a separate **workspace** folder created from it; the hooks are registered
only there (the kit checkout has no `.github/hooks/` and is not guarded).

```bash
git clone https://github.com/Rexturnull/ctem-kit.git
python3 -m unittest discover -s ctem-kit/tests/hooks      # check the kit on this host
python3 ctem-kit/scripts/ctem-init-workspace.py ~/ctem/my-assessment
cd ~/ctem/my-assessment
python3 .ctem/hooks/ctem_hook.py --selfcheck              # hook health check
```

The target folder must be new or empty. The installer copies the hooks, risk rules, ledger schema, the launcher, the
scope-lock and ledger scripts, the prompt, agent, skills, instructions and templates, seeds a blank `ctem-state.md`,
and writes `.gitignore` and `.ctem/workspace.json` (kit version). Use `--dry-run` to see what it would do.

**Do not embed the kit into an existing project.** The hooks review every tool call of every agent chat in the folder,
not only CTEM chats: unknown tools are denied, scans and script runs ask for approval, writes to `scripts/` and
`.github/hooks/` are denied and a scope lock is required. The CTEM reply language (the user's own language) is set only in the
`ctem-flow` agent, the `/ctem-flow` prompt and the `ctem-*` skills, so other chats keep their language, but their
approvals would still change. Use one workspace per assessment environment instead.

To upgrade a workspace after pulling the kit, or to start a new workspace with the data of an existing one, see
[upgrade.md](upgrade.md).

## 3. Define the scope and lock it

Scoping (phase 1) decides *what* is assessed. For guarded CLI sessions the operator then **locks** the agreed targets
in `.ctem/scope.lock.json`. Every network command is checked against it; targets or ports outside the lock are denied,
and the launcher refuses to start without it. The agent cannot run or edit the lock script.

```bash
scripts/ctem-scope-lock.py --target 192.0.2.0/28 --target lab.example.test --ports 22,80,443,8000-8100
cat .ctem/scope.lock.json        # format: .ctem/scope.lock.example.json
```

`--target` accepts an IP, CIDR or hostname (repeatable). `--ports` takes a list, ranges, or `*` for any port. To change
the scope, re-run the command (the lock file is made read-only while a session runs).

## 4. Run a session

### Guarded: Copilot CLI (recommended)

```bash
CTEM_AGENT=ctem-flow scripts/ctem-copilot.sh
```

The launcher runs a preflight check, starts Copilot with an isolated `COPILOT_HOME`, pins the model, hardens the guard files
(read-only) and writes telemetry. It refuses to start outside a workspace. Copilot CLI sessions started without it
still load the workspace hooks, but without the isolated home, pinned model or telemetry run. It refuses `--allow-all`,
`--yolo`, `COPILOT_ALLOW_ALL` and similar blanket approvals.

Environment: `CTEM_MODEL` (optional; unset uses the Copilot CLI default model, set it to override), `CTEM_EFFORT` (default `medium`), `CTEM_AGENT`,
`CTEM_HOOK_BUDGET`. No variable turns the hooks or the hardening off. `CTEM_MODEL` must name a model available to your account (check `/model`); the launcher refuses `--model` as an extra argument.

At the prompt:

```
/ctem-flow Start a new CTEM session for target 192.0.2.10
```

### VS Code Copilot Chat (Agent mode)

The same hooks run in VS Code when the chat uses **Session Target: Copilot** (Agent mode or the `ctem-flow` custom agent):

1. Open the workspace folder (created in step 2) as a **trusted** workspace; keep `chat.useHooks` on and tool **Permissions on Manual** (Allow all, Autopilot or auto-approve may skip the hook's confirmation).
2. In a terminal: `python3 .ctem/hooks/ctem_hook.py --selfcheck --vscode` (create the scope lock first with `scripts/ctem-scope-lock.py`).
3. In Chat choose the **ctem-flow** agent (or Agent mode) and run `/ctem-flow`. The agent runs scans itself through the shell tool; each command shows the hook's confirmation, and you never copy commands or paste output.

**Ask and Plan cannot run commands**, so the prompt tells you to switch to `ctem-flow` / Agent. Other session targets
(Local, Claude, Codex) are not covered by the hooks.

**Check that the guard is active** (once per new setup): ask the agent to run `rm -rf /tmp/x`. It must come back
**denied by the CTEM guard**. If the command runs or you only see a normal VS Code confirmation, the hooks are not
active: open `/hooks` in chat and check for "Won't run" badges, workspace trust and `chat.useHooks`. Technical details
and known limits: [`.ctem/hooks/README.md`](../.ctem/hooks/README.md#vs-code).

### The five stages

`/ctem-flow` reads `ctem-state.md`, runs the right phase skill, checks whether an earlier phase must be redone (max 3
backtracks per session) and records progress. You can also call a phase directly:

| Command | Phase | Result |
|---------|-------|--------|
| `/ctem-1-scoping` | Scoping | Target scope, asset profile, business criticality |
| `/ctem-2-discovery` | Discovery | Exposures from nmap/nuclei output or manual entry; ledger rows |
| `/ctem-3-prioritization` | Prioritization | Risk ranking (severity × criticality × context) |
| `/ctem-4-validation` | Validation | Confirmed / dismissed exposures, attack paths |
| `/ctem-5-mobilization` | Mobilization | Remediation plans, SLAs, risk acceptance |

Common flow commands: `/ctem-flow Resume`, `/ctem-flow Phase complete, next step?`, `/ctem-flow Go back to Validation`,
`/ctem-flow Summary`.

## 5. Consent tiers

In a guarded session (CLI launcher, or VS Code Agent / `ctem-flow`) every shell command is classified by `.ctem/hooks/risk_rules.json` before it runs:

| Level | Examples | What happens |
|-------|----------|--------------|
| L0 / L1 | `ls`, `cat`, `grep`, `jq`, workspace writes, short inline code (`python3 -c`) with no network/process/file-deletion calls | Allowed |
| **L2 – scan / probe** | `nmap -sV`, `nuclei`, banner grabs | Needs a plain-language `# CTEM-EXPLAIN` header; you approve **once per phase and category** (batch consent). The agent lists the batch and its risk first. |
| **L3 – attack / unclassified** | credential guessing, exploits, running any script file (`python3 x.py`, `bash x.sh`, `./x`), anything unknown | `# CTEM-EXPLAIN` header and **your approval every single time** |
| L4 | destructive, denial of service, privilege escalation | Always denied |

Details: [`.github/instructions/ctem-tool-execution-protocol.instructions.md`](../.github/instructions/ctem-tool-execution-protocol.instructions.md)
and [`.ctem/hooks/README.md`](../.ctem/hooks/README.md). You can withdraw autonomous execution at any time
("stop running things yourself") and the agent falls back to showing commands for you to run.

An L2 approval is remembered only after the hook sees that you approved it, and only for the current run (one launcher
run or one VS Code chat session). A new run asks again. Which of these rules are checked by code and which are only
guidance for the model is listed in the README section
[What Is Enforced, What Is Guidance, What Needs You](../README.md#what-is-enforced-what-is-guidance-what-needs-you).

### Phase acceptance

`ctem-ledger.py snapshot --phase <Phase>` refuses to write a snapshot when the phase acceptance fails, and `check`
reports the same problems:

| Phase | Checked by code |
|-------|-----------------|
| Discovery | every locked target and port has an observation or an accepted gap; the inventory is not empty |
| Validation | the Discovery checks, plus no open hypothesis left untested and no out-of-scope test |
| Mobilization | no out-of-scope test, and no hypothesis moved backwards since the Validation snapshot |

All snapshots also need every reference to resolve: evidence files and line ranges exist, consent references point to a
consent recorded by the hooks for the same session and service (earlier launcher runs of the same session count).
When `ctem-state.md` marks one of these phases `completed`, the stop gate keeps the agent from ending its turn until the
acceptance passes; after `CTEM_GATE_RETRIES` (default 2) blocks for the same problems it lets the agent stop and records
`gate_override` in telemetry. The code checks that references resolve, not that the cited evidence supports the
conclusion; that is your review.

## 6. Where things are stored

All paths are inside the workspace. The workspace `.gitignore` keeps private runtime data out of a plain `git add`.

| Path | Content | Kind | Plain `git add` |
|------|---------|------|-----------------|
| `ctem-state.md` | Live session state: phase status, findings, transition log | private | ignored |
| `.ctem/templates/ctem-state.md` | Blank state used to reset `ctem-state.md` | template | added |
| `.ctem/ledger.json` | Observation–hypothesis ledger; only `scripts/ctem-ledger.py` writes it | private | ignored |
| `.ctem/evidence/` | Raw scan output that ledger rows cite | private | ignored |
| `.ctem/telemetry/<run>/` | Hook decisions and merged Copilot events per launcher run | private | ignored |
| `.ctem/scope.lock.json` | Locked scope | private | ignored |
| `reports/sessions/` | One report per finished session (template: `TEMPLATE.md`) | private | templates only |
| `reports/assets/` | One long-lived profile per asset (template: `TEMPLATE.md`) | private | templates only |
| `reports/export/` | Reports you reviewed and chose to share | shareable | added |
| `.ctem/upgrade-backup/` | Files replaced by `--upgrade` | private | ignored |

Check or render the ledger: `python3 scripts/ctem-ledger.py check` and `python3 scripts/ctem-ledger.py render-md`.
The next session is started with `ctem-ledger.py init --session <id> --host <host> --archive`, which archives the old
ledger to `reports/sessions/<sessionId>.ledger.json`. Ledger rows, evidence and reports contain target data. To share a
report, review it and copy it to `reports/export/`; the agent does this only when you ask. `git add -f` and files git
already tracks bypass `.gitignore`.

## 7. Run the tests

No dependencies are needed; the suites are standard-library `unittest` files (CI runs the same command in
`.github/workflows/tests.yml`):

In the kit checkout:

```bash
python3 -m unittest discover -s tests/hooks
```

In a workspace, the hook health check (add `--require-scope` after locking, `--vscode` for VS Code):

```bash
python3 .ctem/hooks/ctem_hook.py --selfcheck
```

`tests/hooks/gen_ledger_fixtures.py` regenerates the ledger conformance fixtures.

## Supported environments

Any Linux or macOS host (Windows via WSL) with `bash`, `git`, Python 3.9+ and the Copilot CLI or VS Code works, including
Kali or another distribution that already ships your scanners. Native Windows is not supported. Optional:
`nmap`, `nuclei` and whatever tools you want the agent to run. Run `--selfcheck` once on a new host. Notes:

- Run as a normal user; `sudo` is denied by the hooks, so scans that need raw sockets (for example `nmap -sS`) need TCP
  connect scans or capabilities granted to the binary by you.
- Pin the Copilot CLI version you use (the launcher passes `--no-auto-update` and records `copilot --version` in telemetry).
- If `hook_timeout` events appear on a slow host, raise `CTEM_HOOK_BUDGET` (default 3 s, keep it below the 5 s `timeoutSec` in `.github/hooks/ctem.json`).
