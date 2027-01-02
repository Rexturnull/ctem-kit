# CTEM Kit

CTEM Kit helps you run the **Gartner CTEM (Continuous Threat Exposure Management)** five-phase process with GitHub Copilot. It provides Copilot skills and prompts for each phase. For the Copilot CLI it also adds optional safety guards: a check on every command, a list of the targets you may test (the scope lock), and a ledger of what was observed and what was concluded.

How it works: download the kit, create a dedicated workspace folder with it, and run `/ctem-flow` against a target you are authorized to assess. It runs on a normal Linux or macOS machine. Kali is optional.

**Full guide: [docs/getting-started.md](docs/getting-started.md)**

## What is CTEM?

CTEM (Continuous Threat Exposure Management) is a five-phase process from Gartner for finding and reducing the ways an organization can be attacked:

1. **Scoping** — Decide what to assess: assets, how important they are to the business, where the attack surface ends
2. **Discovery** — Find exposures: vulnerabilities, misconfigurations, gaps in the attack surface
3. **Prioritization** — Rank exposures by risk: how easy to exploit × business impact × context
4. **Validation** — Check that an exposure is real and can be exploited, and drop false positives
5. **Mobilization** — Write fix plans, assign the work, track it to completion

## How it is built: Prompt + Skills + Data

| Layer | Component | What it does |
|-------|-----------|--------------|
| Workspace note | `copilot-instructions.md` | Tells every chat in the workspace that this is a guarded CTEM workspace (it has no CTEM rules) |
| Flow control | `/ctem-flow` (prompt) | Runs the session: phase changes, backtrack checks, reports |
| Phase work | `/ctem-*` (skills) | One skill per phase, each with its own analysis steps |
| State rules | `ctem-state-protocol.instructions.md` | How to read and write `ctem-state.md` (loaded automatically when that file is used) |
| State and data | `ctem-state.md` | The one place that records session progress |
| Reports | `reports/` | Session reports (`sessions/`) and asset profiles (`assets/`) |

## Quick Start

### What you need

Use the kit in **GitHub Copilot CLI** (recommended) or **VS Code Copilot Chat in Agent mode**. You need:

- A GitHub account with access to GitHub Copilot
- One of: [GitHub Copilot CLI](https://github.com/github/copilot-cli#installation), or [VS Code](https://code.visualstudio.com/) with the GitHub Copilot Chat extension
- Python 3.9+ (standard library only, no `pip install`), `git`, `bash`
- macOS or Linux; on Windows use WSL
- Optional: the scanners you want the agent to run, such as `nmap` and `nuclei`

### Install: create a dedicated workspace

The ctem-kit folder you download is the tool itself. For each assessment, create a dedicated workspace folder with it and work there. The safety guards only run inside a workspace.

```bash
git clone https://github.com/Rexturnull/ctem-kit.git
python3 -m unittest discover -s ctem-kit/tests/hooks       # sanity check of the kit
python3 ctem-kit/scripts/ctem-init-workspace.py ~/ctem/my-assessment
cd ~/ctem/my-assessment
```

`ctem-init-workspace.py` copies the hooks (the checks that run before each command), scripts, prompts, agent, skills, instructions and templates into the new folder. It also writes a `.gitignore` that keeps private data out of git. Keep the ctem-kit folder: you need it to upgrade the workspace later with `python3 ctem-kit/scripts/ctem-init-workspace.py --upgrade ~/ctem/my-assessment` (see [docs/upgrade.md](docs/upgrade.md)).

### How to Use

#### Option A: Guided Workflow (Recommended)

1. In the workspace, lock the targets you are authorized to test: `scripts/ctem-scope-lock.py --target 192.0.2.10 --ports 22,80,443`
2. Start a guarded session: `CTEM_AGENT=ctem-flow scripts/ctem-copilot.sh` (or open the workspace folder in VS Code Copilot Chat)
3. Type:
   ```
   /ctem-flow Start a new CTEM session for target 192.0.2.10
   ```
4. `/ctem-flow` reads `ctem-state.md`, walks you through all five phases, and goes back to an earlier phase when needed.

**Using VS Code (no CLI):**

1. Open the workspace folder in VS Code and choose **Trust** when asked. Hooks do not run in an untrusted folder. Keep the setting `chat.useHooks` on.
2. Lock the scope (step 1 above), then run this in the VS Code terminal: `python3 .ctem/hooks/ctem_hook.py --selfcheck --vscode`. Every check must say `ok`.
3. In the Chat view, set **Session Target: Copilot**, pick the **ctem-flow** agent (or Agent mode), and set Permissions to **Manual**. Allow all and auto-approve can skip the hook's confirmation.
4. Type the `/ctem-flow` prompt from step 3. The agent runs the commands itself, and the hook reviews each one. You do not copy commands or paste output. Ask and Plan cannot run commands, so switch to ctem-flow or Agent.

To check that the guard works in VS Code, see [docs/getting-started.md](docs/getting-started.md#vs-code-copilot-chat-agent-mode).

**Consent tiers (CLI and VS Code Agent):**

- Read-only and local commands run without asking.
- Scans and probes need one approval per phase and category.
- Attacks, exploits, script files and commands the kit does not recognize need your approval every time.
- Destructive or DoS commands are always denied.

More in [docs/getting-started.md](docs/getting-started.md#5-consent-tiers).

#### Option B: Run Individual Phases

You can run any phase on its own as a slash command:

| Command | Phase | What It Does |
|---------|-------|-------------|
| `/ctem-1-scoping` | 1. Scoping | Define the target scope and list the assets |
| `/ctem-2-discovery` | 2. Discovery | Read tool output and identify exposures |
| `/ctem-3-prioritization` | 3. Prioritization | Score and rank exposures by risk |
| `/ctem-4-validation` | 4. Validation | Check exploitability and drop false positives |
| `/ctem-5-mobilization` | 5. Mobilization | Write fix plans and action items |

> **Note**: When you run phases one by one, you keep the phase order and update `ctem-state.md` yourself. In Option A, `/ctem-flow` does this for you.

#### Option C: Resume a Session

If you stopped in the middle of a session:

1. Open Copilot Chat
2. Type:
   ```
   /ctem-flow Resume
   ```
3. `/ctem-flow` reads `ctem-state.md` and continues where you left off

#### Common Commands

| What You Want | What to Type |
|---------------|-------------|
| Start a new session | `/ctem-flow Start new session for <target>` |
| Continue | `/ctem-flow Resume` |
| After a phase completes | `/ctem-flow Phase complete, next step?` |
| Redo a phase | `/ctem-flow Go back to Validation` |
| Skip ahead | `/ctem-flow Skip to Mobilization` |
| Session summary | `/ctem-flow Summary` |

## Dedicated Workspace (Default)

Use one workspace folder per assessment, create it with `scripts/ctem-init-workspace.py`, and put nothing else in it.

- **Why not use an existing project?** The hooks in `.github/hooks/ctem.json` check every tool call of every agent chat in the folder, not only CTEM chats. Unknown tools are denied. Scans and script runs ask for approval. Writes to `scripts/` or `.github/hooks/` are denied. A scope lock is required. Your normal coding chats in that project would run into these rules. For this reason the installer refuses a folder that is not empty, and adding the kit to a project by hand is not supported.
- **Reply language.** CTEM replies in the language you write in. If that is unclear, it uses the language of your first message in the session. This rule is written only in the `ctem-flow` agent, the `/ctem-flow` prompt and the `ctem-*` skills. `copilot-instructions.md` has no language rule, so other chats keep their normal language. To change it, edit the "Reply Language" line in those files under `workspace-template/`, then upgrade your workspaces.
- **The ctem-kit folder is not a workspace.** It has no hook config, so nothing guards your work on the kit itself, and `scripts/ctem-copilot.sh` refuses to start there. In a workspace, no environment variable or switch turns the guards off.

What lives where in a workspace:

| Kind | Paths | Plain `git add` |
|------|-------|-----------------|
| Kit files and empty templates (from the kit; replaced by `--upgrade`) | `.github/`, `.ctem/hooks/`, `.ctem/schema/`, `.ctem/templates/`, `.ctem/scope.lock.example.json`, `scripts/`, `reports/README.md`, `reports/*/TEMPLATE.md`, `.ctem/workspace.json` | included |
| Private runtime data (target data, consent records) | `ctem-state.md`, `.ctem/ledger.json*`, `.ctem/evidence/`, `.ctem/telemetry/`, `.ctem/scope.lock.json`, `reports/sessions/`, `reports/assets/`, `.ctem/upgrade-backup/` | ignored |
| Reports you reviewed and chose to share | `reports/export/` | included |

## Project Structure

The kit repository:

```
ctem-kit/
├── workspace-template/                  # Files that exist only in a user workspace
│   ├── .github/
│   │   ├── copilot-instructions.md      # Workspace note (no CTEM rules, no language rule)
│   │   ├── hooks/ctem.json              # Registers the guards (active only in a workspace)
│   │   ├── agents/ctem-flow.agent.md    # ctem-flow custom agent
│   │   ├── instructions/                # State, tool-execution, hook-explain and report rules
│   │   ├── prompts/ctem-flow.prompt.md  # Workflow controller (session lifecycle, backtrack, reports)
│   │   └── skills/ctem-*/SKILL.md       # Phase 1-5 skills
│   ├── .ctem/templates/ctem-state.md    # Blank session state
│   ├── .ctem/scope.lock.example.json    # Scope lock format
│   ├── reports/                         # Report templates and export/ folder
│   ├── .gitignore                       # Keeps private runtime data out of git
│   └── README.md                        # Short workspace readme
├── .ctem/hooks/                         # Hook code and risk rules (single source; copied into workspaces)
├── .ctem/schema/                        # Ledger schema (copied into workspaces)
├── scripts/                             # ctem-init-workspace.py, plus ctem-copilot.sh, ctem-scope-lock.py, ctem-ledger.py (copied)
├── tests/hooks/                         # Hook, ledger, workspace and docs tests
├── .github/workflows/tests.yml          # CI
└── docs/                                # getting-started.md, upgrade.md
```

A workspace has the same layout as `workspace-template/`, plus `.ctem/hooks/`, `.ctem/schema/` and the three runtime scripts in `scripts/`. The guard rules name paths such as `scripts/**` and `.github/hooks/**`, so they apply in a workspace as written.

### File Roles Explained

| File | Role | Who Uses It |
|------|------|-------------|
| `copilot-instructions.md` | Short workspace note. The CTEM rules and reply language are in the flow prompt, agent, skills and instructions. | AI (loaded automatically) |
| `ctem-state-protocol.instructions.md` | Format rules for the state file: how to read and write `ctem-state.md`, and which checks come first. It has no backtrack logic or report timing. | AI (loaded automatically when `ctem-state.md` is used) |
| `ctem-flow.prompt.md` | The flow controller: session start and end, phase changes, backtrack checks, protection when a session starts, and reports. The single entry point. | You, with `/ctem-flow` |
| `ctem-1-scoping/SKILL.md` | Phase 1: define scope, list assets, map the attack surface. | You, with `/ctem-1-scoping` |
| `ctem-2-discovery/SKILL.md` | Phase 2: read scan output and identify exposures. | You, with `/ctem-2-discovery` |
| `ctem-3-prioritization/SKILL.md` | Phase 3: score and rank exposures. | You, with `/ctem-3-prioritization` |
| `ctem-4-validation/SKILL.md` | Phase 4: check exploitability in three steps (reasoning, generation, parsing). | You, with `/ctem-4-validation` |
| `ctem-5-mobilization/SKILL.md` | Phase 5: write fix plans and track remediation. | You, with `/ctem-5-mobilization` |
| `ctem-state.md` | Live session state (private, ignored by git). It records finished phases, finding summaries and backtrack history. When you start a new session it is reset from `.ctem/templates/ctem-state.md`, with a protection check. | AI reads and writes; you can read it |
| `reports/sessions/TEMPLATE.md` | Session report template. Copied and filled in after each CTEM round. | AI writes; you can read it |
| `reports/assets/TEMPLATE.md` | Asset profile template. One per machine, created or updated when all five phases are done. | AI updates; you can read it |

## What Is Enforced, What Is Guidance, What Needs You

The kit has three kinds of rules. Only the first kind is checked by a program. Do not count on the other two as safety controls.

### (a) Enforced by the program

The rules below are blocked by the program itself, not just asked of the AI. Even if the AI tries to break one, it is
stopped.

They work only when both of these are true:

- **You start the AI the right way**: with `scripts/ctem-copilot.sh` for Copilot CLI, or in VS Code with Agent mode or
  `ctem-flow` (Session Target: Copilot).
- **You are in a workspace folder**: one created with `scripts/ctem-init-workspace.py`.

If either is missing, for example in Ask mode or in another folder, these rules do not apply.

The last column, **Code / event**, is for checking later: when the program blocks something, it writes this code to
`.ctem/telemetry/<run>/telemetry.jsonl`, so you can see which rule fired and why. `—` means the rule only shows a
message on screen and writes no record.

<!-- enforced-guards:start -->
| Guard | Code / event | What happens | Implemented in |
|-------|------|--------------|----------------|
| Destructive, DoS and privilege commands | `destructive`, `dos`, `privilege` | Always denied (level 4 classes) | `.ctem/hooks/risk_rules.json` `commands` |
| Backup deny list | `deny_tool` | Denied by the hook and by the CLI's `--deny-tool` list (launcher) | `.ctem/hooks/ctem_hooks/policy.py` `deny_tool_match` |
| Unknown tools | `unknown_tool` | Any tool not listed in `risk_rules.json` `tools` is denied | `.ctem/hooks/ctem_hooks/policy.py` `_decide_tool` |
| Shell constructs that cannot be checked | `unparseable` | Denied: pipes into shells, loops, `eval`, command substitution and similar | `.ctem/hooks/ctem_hooks/rules.py` `unparseable` |
| Variables that change how commands are found | `dangerous_env` | Denied | `.ctem/hooks/ctem_hooks/rules.py` `dangerous_env` |
| Scope lock | `scope` | Denied: a network command whose target or port is outside `.ctem/scope.lock.json`, or whose target cannot be read. The launcher will not start without a lock | `.ctem/hooks/ctem_hooks/scope.py` `extract` |
| Guard files are read-only for the agent | `protected_path`, `operator_only` | Denied: writes to hooks, hook config, `scripts/`, the scope lock, telemetry and `ledger.json`, and running scripts only you may run, such as `ctem-scope-lock.py` | `.ctem/hooks/ctem_hooks/paths.py` `check_write` |
| Writes stay in the workspace | `out_of_bounds_write` | Writes outside the workspace and `/tmp` are denied | `.ctem/hooks/ctem_hooks/paths.py` `check_write` |
| Evidence is append-only | `evidence_append_only` | Overwriting an existing file under `.ctem/evidence/` is denied | `.ctem/hooks/ctem_hooks/paths.py` `evidence_append_only` |
| Secrets are not readable | `sensitive_read` | Reads of SSH keys, cloud credentials, `.env` files and similar are denied | `.ctem/hooks/ctem_hooks/paths.py` `check_read` |
| Plain-language header | — | Scan (L2) and attack/unclassified (L3) commands are denied unless they start with a filled-in `# CTEM-EXPLAIN` header | `.ctem/hooks/ctem_hooks/explain.py` `parse_header` |
| Consent tiers | `grant_recorded` | L2 asks once per class and phase, and your approval is saved only after the CLI has recorded it. L3 asks every time. An approval never carries over to another run or chat session | `.ctem/hooks/ctem_hooks/grants.py` `confirm` |
| Fail closed | `hook_error`, `hook_timeout`, `permission_fallthrough` | The call is denied if the hook fails, gets a bad payload, runs out of time, cannot find `python3`, or the request reaches the last-resort `permissionRequest` check | `.ctem/hooks/ctem_hook.py` `_watchdog` |
| Ledger writes | — | `scripts/ctem-ledger.py` refuses any change that breaks the schema, references, consent records, immutability or the snapshot chain. `snapshot` runs the phase acceptance check and writes nothing if it fails | `scripts/ctem-ledger.py` `save` |
| Ledger feedback after writes | `ledger_validation` | When a tool call changes `ledger.json`, the problems are sent back to the agent. This is feedback, not a block | `.ctem/hooks/ctem_hooks/ledger_checks.py` `validate_if_changed` |
| Stop gate | `gate_block`, `gate_override` | When `ctem-state.md` marks Discovery, Validation or Mobilization `completed`, or a new snapshot appears, the agent cannot stop until that phase passes its acceptance check. After `CTEM_GATE_RETRIES` (default 2) blocks for the same problems, it may stop, and `gate_override` is logged | `.ctem/hooks/ctem_hooks/registration_gate.py` `check_on_stop` |
| Always on in a workspace | — | No environment variable or switch turns the hooks off or swaps the risk rules. The ctem-kit folder itself registers no hooks | `.ctem/hooks/ctem_hooks/common.py` `rules_path` |
| Launcher hardening | `session_header` | Refuses blanket-approval flags and `COPILOT_ALLOW_ALL`, fixes the reasoning effort, isolates `COPILOT_HOME`, makes guard files read-only, and runs a preflight check | `scripts/ctem-copilot.sh` `DENY_ARGS` |
<!-- enforced-guards:end -->

The ledger checks prove that references resolve: an evidence file and line range exist, and a consent event was recorded for the same service. They do **not** prove that the cited lines support the conclusion.

### (b) Guidance only (written in prompts, skills and instructions)

The model is asked to follow these, but no program checks them:

- The five-phase order when you call skills directly
- The backtrack check and the limit of 3 backtracks
- The Phase Skip / Override Policy and the Field Completion Policy
- What `ctem-state.md` contains and how it is laid out (the hooks read only its `Session ID` row, `Current Phase` row and Phase Status table)
- The plain-language explanation in chat before a consent request
- How reports are written and how the asset registry is laid out
- The scoring and prioritization method, and the fix advice
- The reply language

Source files: `.github/prompts/ctem-flow.prompt.md`, `.github/agents/ctem-flow.agent.md`, `.github/instructions/`, `.github/skills/`.

### (c) Needs human judgment

- Whether you are authorized to assess the target, and what goes into the scope lock.
- Every approval prompt: read the `CTEM-EXPLAIN` text and the command before you approve. Keep VS Code Permissions on **Manual**, because auto-approve levels can skip the hook's question.
- Whether the evidence really supports a `verified` or `ruled-out` row (check a sample), and whether the priorities and fix advice suit your environment.
- Accepting a risk (`accept-gap`, or risk acceptance in Mobilization), and what you share: read the ledger rows, evidence and reports before they leave your machine.

## Where Things Are Stored

Inside the workspace, these are private and ignored by git:

- `ctem-state.md` (session state)
- `.ctem/ledger.json` and `.ctem/evidence/` (findings and raw scan output)
- `.ctem/telemetry/` (what the hooks decided)
- `reports/sessions/` and `reports/assets/` (reports and asset profiles)

`reports/export/` holds the reports you chose to share. Details in [docs/getting-started.md](docs/getting-started.md#6-where-things-are-stored).

## Data Handling

Everything the agent sees is sent to the Copilot model as part of the conversation. That includes scan output, service banners and ledger entries. So:

- Use the kit only against targets you are authorized to assess, and keep the scope lock tight.
- Treat `.ctem/`, `ctem-state.md` and `reports/` as sensitive. The workspace `.gitignore` keeps the private parts out of a plain `git add`. But `git add -f`, files git already tracks, and copies you make elsewhere are your responsibility.
- Review a report before you copy it to `reports/export/`.

## Running the Tests

```bash
python3 -m unittest discover -s tests/hooks
```

CI (`.github/workflows/tests.yml`) runs the same command. `tests/hooks/test_docs_consistency.py` fails when this README, the guides or the instructions name a file, command, flag, environment variable or guard that the code does not have.

## Backtracking

CTEM is not a straight line. Validating an exposure can reveal a new attack surface, and then you need to go back to Discovery.

### How It Works

- After each phase, `/ctem-flow` runs a **Backtrack Check**.
- It compares the new findings with the earlier phases' results in `ctem-state.md`.
- If you should go back, it tells you which phase and why.
- You can also ask to go back at any time.
- A session allows at most **3 backtracks**, so it cannot loop forever.

### Backtrack Flow

```
Scoping → Discovery → Prioritization → Validation ──→ Mobilization
                                            │
            ┌───────────────────────────────┘
            │ (new exposures found during validation)
            ▼
         Discovery → Prioritization → Validation → Mobilization
```

## Extending the Kit

### Adding Detail to a Phase Skill

Edit the matching `SKILL.md` under `workspace-template/.github/skills/ctem-<phase>/` in the kit. Then run `scripts/ctem-init-workspace.py --upgrade <workspace>`. The paths below are inside `workspace-template/`.

### Adding Reference Materials

Create a `references/` folder inside any skill folder:

```
.github/skills/ctem-4-validation/
├── SKILL.md
└── references/
    ├── attack-path-reasoning.md
    ├── exploit-validation.md
    └── result-analysis.md
```

Link to them from `SKILL.md` with relative links: `[Attack Path Reasoning](./references/attack-path-reasoning.md)`

### Adding Assets / Templates

Create an `assets/` folder inside any skill folder for reusable templates:

```
.github/skills/ctem-5-mobilization/
├── SKILL.md
└── assets/
    └── remediation-report-template.md
```

## License

MIT
