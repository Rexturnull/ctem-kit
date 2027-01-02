# Getting started with ctem-kit

ctem-kit runs the five-phase Gartner **CTEM** process (Scoping → Discovery → Prioritization → Validation → Mobilization) inside GitHub Copilot. It is a set of Copilot skills, prompts, a custom agent and instructions. For the Copilot CLI it also adds safety guards: a check on every command (the hooks), a scope lock, a ledger of observations and hypotheses, and a launcher.

> Only test targets you own or are explicitly authorized to assess. The hooks reduce accidents. They do not replace authorization.

## 1. Prerequisites

Run the kit in **GitHub Copilot CLI** (recommended) or **VS Code Copilot Chat in Agent mode**. Other chat tools and modes are not supported.

| Need | Why |
|------|-----|
| A GitHub account with access to **GitHub Copilot** | Both ways of running the kit use Copilot. |
| **GitHub Copilot CLI** (`copilot`) | Recommended. Install: <https://github.com/github/copilot-cli#installation> |
| *or* **VS Code + GitHub Copilot Chat extension** | Use Agent mode or the `ctem-flow` agent. See [VS Code Copilot Chat](#vs-code-copilot-chat-agent-mode). |
| **Python 3.9+** (standard library only) | Runs the hooks, ledger tool, scope lock, launcher and tests. No `pip install` needed. |
| `git`, `bash` | For the install and the launcher. Linux or macOS; on Windows use WSL. |
| Scanners such as `nmap`, `nuclei` (optional) | For scans the agent runs, or that you run yourself. You can also enter results from any other tool by hand. |

See [Supported environments](#supported-environments).

## 2. Create a dedicated workspace

The ctem-kit folder you download is the tool itself. For each assessment, create a dedicated **workspace** folder with it and work there. The hooks are registered only in the workspace. The ctem-kit folder has no `.github/hooks/`, so it is not guarded.

```bash
git clone https://github.com/Rexturnull/ctem-kit.git
python3 -m unittest discover -s ctem-kit/tests/hooks      # check the kit on this host
python3 ctem-kit/scripts/ctem-init-workspace.py ~/ctem/my-assessment
cd ~/ctem/my-assessment
python3 .ctem/hooks/ctem_hook.py --selfcheck              # hook health check
```

The target folder must be new or empty. The installer copies in the hooks, risk rules, ledger schema, launcher, scope-lock and ledger scripts, prompt, agent, skills, instructions and templates. It also creates a blank `ctem-state.md`, a `.gitignore`, and `.ctem/workspace.json`, which records which kit commit the workspace came from. Add `--dry-run` to see what it would do without changing anything.

**Do not put the kit into an existing project.** The hooks check every tool call of every agent chat in the folder, not only CTEM chats. Unknown tools are denied. Scans and script runs ask for approval. Writes to `scripts/` and `.github/hooks/` are denied. A scope lock is required. The CTEM reply language (your own language) is set only in the `ctem-flow` agent, the `/ctem-flow` prompt and the `ctem-*` skills, so other chats keep their language. Their approval prompts would change, though. Use one workspace per assessment.

To upgrade a workspace after you pull the kit, or to start a new workspace with the data of an existing one, see [upgrade.md](upgrade.md).

## 3. Define the scope and lock it

Scoping (phase 1) decides *what* you assess. Then you lock the agreed targets in `.ctem/scope.lock.json`. This is the list of targets you are allowed to test. Every network command is checked against it. A target or port that is not on the list is denied, and the launcher will not start without the lock. The agent cannot run or edit the lock script.

```bash
scripts/ctem-scope-lock.py --target 192.0.2.0/28 --target lab.example.test --ports 22,80,443,8000-8100
cat .ctem/scope.lock.json        # format: .ctem/scope.lock.example.json
```

`--target` takes an IP, a CIDR range or a hostname. You can repeat it. `--ports` takes a list, ranges, or `*` for any port. To change the scope, run the command again. The lock file is read-only while a session runs.

## 4. Run a session

### Guarded: Copilot CLI (recommended)

```bash
CTEM_AGENT=ctem-flow scripts/ctem-copilot.sh
```

The launcher runs a preflight check, starts Copilot with its own isolated `COPILOT_HOME`, fixes the model, makes the guard files read-only, and writes telemetry. It will not start outside a workspace. It refuses `--allow-all`, `--yolo`, `COPILOT_ALLOW_ALL` and similar blanket approvals.

If you start Copilot CLI without the launcher, it loads the workspace hooks too. But you get no isolated home, no fixed model and no telemetry run.

Environment variables:

- `CTEM_MODEL` (optional): the model to use. If unset, the Copilot CLI default model is used. It must be a model your account can use (check `/model`). The launcher refuses `--model` as an extra argument.
- `CTEM_EFFORT` (default `medium`)
- `CTEM_AGENT`
- `CTEM_HOOK_BUDGET`

No variable turns the hooks or the hardening off.

At the prompt:

```
/ctem-flow Start a new CTEM session for target 192.0.2.10
```

### VS Code Copilot Chat (Agent mode)

The same hooks run in VS Code when the chat uses **Session Target: Copilot** (Agent mode or the `ctem-flow` custom agent):

1. Open the workspace folder (from step 2) as a **trusted** workspace. Keep `chat.useHooks` on and tool **Permissions on Manual**. Allow all, Autopilot and auto-approve can skip the hook's confirmation.
2. In a terminal, run `python3 .ctem/hooks/ctem_hook.py --selfcheck --vscode`. Create the scope lock first with `scripts/ctem-scope-lock.py`.
3. In Chat, choose the **ctem-flow** agent (or Agent mode) and run `/ctem-flow`. The agent runs scans itself through the shell tool. Each command shows the hook's confirmation. You do not copy commands or paste output.

**Ask and Plan cannot run commands**, so the prompt tells you to switch to `ctem-flow` or Agent. Other session targets (Local, Claude, Codex) are not covered by the hooks.

**Check that the guard works** (once for each new setup): ask the agent to run `rm -rf /tmp/x`. It must come back **denied by the CTEM guard**. If the command runs, or you only see a normal VS Code confirmation, the hooks are not active. Open `/hooks` in chat and look for "Won't run" badges, then check workspace trust and `chat.useHooks`. Technical details and known limits: [`.ctem/hooks/README.md`](../.ctem/hooks/README.md#vs-code).

### The five phases

`/ctem-flow` reads `ctem-state.md`, runs the right phase skill, checks whether an earlier phase must be redone (at most 3 backtracks per session), and records progress. You can also call a phase directly:

| Command | Phase | Result |
|---------|-------|--------|
| `/ctem-1-scoping` | Scoping | Target scope, asset profile, business criticality |
| `/ctem-2-discovery` | Discovery | Exposures from nmap/nuclei output or manual entry; ledger rows |
| `/ctem-3-prioritization` | Prioritization | Risk ranking (severity × criticality × context) |
| `/ctem-4-validation` | Validation | Confirmed or dismissed exposures, attack paths |
| `/ctem-5-mobilization` | Mobilization | Fix plans, SLAs, risk acceptance |

Common flow commands: `/ctem-flow Resume`, `/ctem-flow Phase complete, next step?`, `/ctem-flow Go back to Validation`, `/ctem-flow Summary`.

## 5. Consent tiers

In a guarded session (the CLI launcher, or VS Code Agent / `ctem-flow`), every shell command is classified by `.ctem/hooks/risk_rules.json` before it runs:

| Level | Examples | What happens |
|-------|----------|--------------|
| L0 / L1 | `ls`, `cat`, `grep`, `jq`, workspace writes, short inline code (`python3 -c`) with no network, process or file-deletion calls | Allowed |
| **L2 – scan / probe** | `nmap -sV`, `nuclei`, banner grabs | Needs a plain-language `# CTEM-EXPLAIN` header. You approve **once per phase and category** (batch consent). The agent lists the batch and its risk first. |
| **L3 – attack / unclassified** | credential guessing, exploits, running any script file (`python3 x.py`, `bash x.sh`, `./x`), anything unknown | Needs a `# CTEM-EXPLAIN` header and **your approval every time** |
| L4 | destructive, denial of service, privilege escalation | Always denied |

Details: [`.github/instructions/ctem-tool-execution-protocol.instructions.md`](../.github/instructions/ctem-tool-execution-protocol.instructions.md) and [`.ctem/hooks/README.md`](../.ctem/hooks/README.md). You can take back autonomous execution at any time ("stop running things yourself"). The agent then shows you the commands to run yourself.

An L2 approval is remembered only after the hook sees that you approved it, and only for the current run (one launcher run or one VS Code chat session). A new run asks again. The README section [What Is Enforced, What Is Guidance, What Needs You](../README.md#what-is-enforced-what-is-guidance-what-needs-you) lists which of these rules the code checks and which are only guidance for the model.

### Phase acceptance

`ctem-ledger.py snapshot --phase <Phase>` refuses to write a snapshot when the phase acceptance fails. `check` reports the same problems:

| Phase | Checked by code |
|-------|-----------------|
| Discovery | every locked target and port has an observation or an accepted gap; the inventory is not empty |
| Validation | the Discovery checks, plus no open hypothesis left untested and no out-of-scope test |
| Mobilization | no out-of-scope test, and no hypothesis moved backwards since the Validation snapshot |

Every snapshot also needs all references to resolve. Evidence files and line ranges must exist. A consent reference must point to a consent that the hooks recorded for the same session and service (earlier launcher runs of the same session count).

When `ctem-state.md` marks one of these phases `completed`, the stop gate keeps the agent from ending its turn until the acceptance passes. After `CTEM_GATE_RETRIES` (default 2) blocks for the same problems, it lets the agent stop and records `gate_override` in telemetry.

The code checks that references resolve. It does not check that the cited evidence supports the conclusion. That is your review.

## 6. Where things are stored

All paths are inside the workspace. The workspace `.gitignore` keeps private runtime data out of a plain `git add`.

| Path | Content | Kind | Plain `git add` |
|------|---------|------|-----------------|
| `ctem-state.md` | Live session state: phase status, findings, transition log | private | ignored |
| `.ctem/templates/ctem-state.md` | Blank state used to reset `ctem-state.md` | template | added |
| `.ctem/ledger.json` | Observation–hypothesis ledger; only `scripts/ctem-ledger.py` writes it | private | ignored |
| `.ctem/evidence/` | Raw scan output that ledger rows cite | private | ignored |
| `.ctem/telemetry/<run>/` | Hook decisions and merged Copilot events for each launcher run | private | ignored |
| `.ctem/scope.lock.json` | Locked scope | private | ignored |
| `reports/sessions/` | One report per finished session (template: `TEMPLATE.md`) | private | templates only |
| `reports/assets/` | One long-lived profile per asset (template: `TEMPLATE.md`) | private | templates only |
| `reports/export/` | Reports you reviewed and chose to share | shareable | added |
| `.ctem/upgrade-backup/` | Files replaced by `--upgrade` | private | ignored |

To check or render the ledger: `python3 scripts/ctem-ledger.py check` and `python3 scripts/ctem-ledger.py render-md`.

To start the next session, run `ctem-ledger.py init --session <id> --host <host> --archive`. It saves the old ledger to `reports/sessions/<sessionId>.ledger.json`.

Ledger rows, evidence and reports contain target data. To share a report, review it and copy it to `reports/export/`. The agent does this only when you ask. `git add -f` and files git already tracks bypass `.gitignore`.

## 7. Run the tests

You need no dependencies. The tests are standard-library `unittest` files, and CI runs the same command in `.github/workflows/tests.yml`.

In the ctem-kit folder:

```bash
python3 -m unittest discover -s tests/hooks
```

In a workspace, run the hook health check (add `--require-scope` after locking, and `--vscode` for VS Code):

```bash
python3 .ctem/hooks/ctem_hook.py --selfcheck
```

`tests/hooks/gen_ledger_fixtures.py` regenerates the ledger conformance fixtures.

## Supported environments

Any Linux or macOS machine (Windows via WSL) with `bash`, `git`, Python 3.9+ and the Copilot CLI or VS Code works. That includes Kali or another distribution that already has your scanners. Native Windows is not supported. Optional: `nmap`, `nuclei` and any other tools you want the agent to run. Run `--selfcheck` once on a new machine. Notes:

- Run as a normal user. The hooks deny `sudo`, so scans that need raw sockets (for example `nmap -sS`) need TCP connect scans, or capabilities that you grant to the binary yourself.
- Pin the Copilot CLI version you use. The launcher passes `--no-auto-update` and records `copilot --version` in telemetry.
- If `hook_timeout` events appear on a slow machine, raise `CTEM_HOOK_BUDGET` (default 3 s; keep it below the 5 s `timeoutSec` in `.github/hooks/ctem.json`).
