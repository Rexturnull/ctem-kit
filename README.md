# CTEM Kit

A toolkit that automates the **Gartner CTEM (Continuous Threat Exposure Management)** five-phase workflow with GitHub Copilot skills and prompts, plus an optional guard layer for the Copilot CLI (command-review hooks, scope lock, observation–hypothesis ledger).

It is a general-purpose kit: download it, create a dedicated workspace from it, point it at a target you are authorized to assess, and run `/ctem-flow`. It works on any normal Linux or macOS environment; Kali is optional.

**Full guide: [docs/getting-started.md](docs/getting-started.md)**

## What is CTEM?

CTEM (Continuous Threat Exposure Management) is a five-phase framework introduced by Gartner for proactively managing an organization's threat exposure:

1. **Scoping** — Define what's in scope: assets, business criticality, attack surface boundaries
2. **Discovery** — Find exposures: vulnerabilities, misconfigurations, attack surface gaps
3. **Prioritization** — Rank exposures by risk: exploitability × business impact × context
4. **Validation** — Verify exposures are real and exploitable, filter false positives
5. **Mobilization** — Generate remediation plans, assign actions, track resolution

## Architecture: Prompt + Skills + Data

| Layer | Component | Purpose |
|-------|-----------|---------|
| Workspace Note | `copilot-instructions.md` | Tells every chat in the workspace that it is a guarded CTEM workspace (no CTEM rules) |
| Flow Control | `/ctem-flow` (prompt) | Session lifecycle, phase transitions, backtrack checks, report generation |
| Phase Execution | `/ctem-*` (skills) | Independent, phase-specific analysis logic |
| State Governance | `ctem-state-protocol.instructions.md` | Read/write format rules for `ctem-state.md` (auto-loaded when state file is accessed) |
| State & Data | `ctem-state.md` | Single source of truth for session progress |
| Reports | `reports/` | Session reports (`sessions/`) and asset profiles (`assets/`) |

## Quick Start

### What you need

The kit is meant to run in **GitHub Copilot CLI** (recommended) or **VS Code Copilot Chat in Agent mode**. Prepare:

- A GitHub account with access to GitHub Copilot
- One of: [GitHub Copilot CLI](https://github.com/github/copilot-cli#installation), or [VS Code](https://code.visualstudio.com/) with the GitHub Copilot Chat extension
- Python 3.9+ (standard library only, no `pip install`), `git`, `bash`
- macOS or Linux; on Windows use WSL
- Optional: the scanners you want the agent to run, such as `nmap` and `nuclei`

### Install: create a dedicated workspace

The kit checkout is the source; you work in a separate workspace created from it. The guards are active only in a
workspace, never in the kit checkout itself.

```bash
git clone https://github.com/Rexturnull/ctem-kit.git
python3 -m unittest discover -s ctem-kit/tests/hooks       # sanity check of the kit
python3 ctem-kit/scripts/ctem-init-workspace.py ~/ctem/my-assessment
cd ~/ctem/my-assessment
```

`ctem-init-workspace.py` copies the hooks, scripts, prompts, agent, skills, instructions and templates into the new
folder and writes a `.gitignore` that keeps private runtime data out of git. Keep the kit checkout to upgrade the
workspace later: `python3 ctem-kit/scripts/ctem-init-workspace.py --upgrade ~/ctem/my-assessment` (see
[docs/upgrade.md](docs/upgrade.md)).

### How to Use

#### Option A: Guided Workflow (Recommended)

1. In the workspace, lock the scope you are authorized to test: `scripts/ctem-scope-lock.py --target 192.0.2.10 --ports 22,80,443`
2. Start a guarded session: `CTEM_AGENT=ctem-flow scripts/ctem-copilot.sh` (or open the workspace folder in VS Code Copilot Chat)
3. Type:
   ```
   /ctem-flow Start a new CTEM session for target 192.0.2.10
   ```
4. The flow controller reads `ctem-state.md`, guides you through all five phases, handles transitions and manages backtracking

**Using VS Code instead of the CLI:**

1. Open the workspace folder in VS Code and choose **Trust** when asked (hooks do not run in an untrusted folder). Keep the setting `chat.useHooks` on.
2. After locking the scope (step 1 above), run in the VS Code terminal: `python3 .ctem/hooks/ctem_hook.py --selfcheck --vscode`. Every check must be `ok`.
3. In the Chat view set **Session Target: Copilot**, pick the **ctem-flow** agent (or Agent mode), and set Permissions to **Manual** (Allow all / auto-approve may skip the hook's confirmation).
4. Type the `/ctem-flow` prompt from step 3. The agent runs commands itself and each one is reviewed by the hook; you never copy commands or paste output. Ask and Plan cannot run commands, so switch to ctem-flow / Agent.

To check that the guard is active in VS Code, see [docs/getting-started.md](docs/getting-started.md#vs-code-copilot-chat-agent-mode).

**Consent tiers (CLI and VS Code Agent):** read-only and local commands run freely; scans and probes need one approval per phase and category; attacks, exploits, script files and unclassified commands need your approval every time; destructive or DoS commands are always denied. See [docs/getting-started.md](docs/getting-started.md#5-consent-tiers).

#### Option B: Run Individual Phases

You can run any phase independently as a slash command:

| Command | Phase | What It Does |
|---------|-------|-------------|
| `/ctem-1-scoping` | 1. Scoping | Define target scope and asset inventory |
| `/ctem-2-discovery` | 2. Discovery | Parse tool outputs, identify exposures |
| `/ctem-3-prioritization` | 3. Prioritization | Score and rank exposures by risk |
| `/ctem-4-validation` | 4. Validation | Verify exploitability, filter false positives |
| `/ctem-5-mobilization` | 5. Mobilization | Generate remediation plans and action items |

> **Note**: When running phases individually, you are responsible for managing the phase order and updating `ctem-state.md`. The `/ctem-flow` prompt handles this for you in Option A.

#### Option C: Resume a Session

If you stopped mid-session:

1. Open Copilot Chat
2. Type:
   ```
   /ctem-flow Resume
   ```
3. The flow controller reads `ctem-state.md` and picks up where you left off

#### Common Commands

| What You Want | What to Type |
|---------------|-------------|
| Start new session | `/ctem-flow Start new session for <target>` |
| Continue | `/ctem-flow Resume` |
| After a phase completes | `/ctem-flow Phase complete, next step?` |
| Redo a phase | `/ctem-flow Go back to Validation` |
| Override recommendation | `/ctem-flow Skip to Mobilization` |
| Session summary | `/ctem-flow Summary` |

## Dedicated Workspace (Default)

Use one folder per assessment environment, created by `scripts/ctem-init-workspace.py`, and nothing else in it.

- **Why not inside an existing project?** The hooks in `.github/hooks/ctem.json` review every tool call of every agent
  chat in the folder, not only CTEM chats: unknown tools are denied, scans and script runs ask for approval, writes to
  `scripts/` or `.github/hooks/` are denied, and a scope lock is required. Normal coding chats in that project would hit
  these rules. The installer therefore refuses a folder that is not empty; embedding the kit by hand is not supported.
- **Reply language.** The CTEM workflow answers in the language the user writes in (if unclear, the language of the user's first message in the session). That rule lives only in the
  `ctem-flow` agent, the `/ctem-flow` prompt and the `ctem-*` skills; `copilot-instructions.md` contains no language
  rule, so other chats keep their normal language. To change this rule, edit the "Reply Language" line
  in those files in `workspace-template/` and upgrade your workspaces.
- **The kit checkout is not a workspace.** It has no hook config, so developing the kit is not guarded and
  `scripts/ctem-copilot.sh` refuses to start there. There is no environment variable or switch that turns the guards
  off in a workspace.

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

A workspace has the same layout as `workspace-template/` plus `.ctem/hooks/`, `.ctem/schema/` and the three runtime
scripts in `scripts/`, so the guard rules (which name paths such as `scripts/**` and `.github/hooks/**`) apply there
unchanged.

### File Roles Explained

| File | Role | Who Uses It |
|------|------|-------------|
| `copilot-instructions.md` | Short workspace note; CTEM rules and the reply language live in the flow prompt, agent, skills and instructions. | AI (auto-loaded) |
| `ctem-state-protocol.instructions.md` | State file format rules: how to read/write `ctem-state.md`, prerequisite checks. Does NOT contain backtrack logic or report timing. | AI (auto-loaded when `ctem-state.md` is accessed) |
| `ctem-flow.prompt.md` | Workflow controller: session lifecycle, phase transitions, backtrack checks, session start protection, and report generation. Single entry point. | User invokes via `/ctem-flow` |
| `ctem-1-scoping/SKILL.md` | Phase 1 logic. Defines scope, inventories assets, maps attack surface. | User invokes via `/ctem-1-scoping` |
| `ctem-2-discovery/SKILL.md` | Phase 2 logic. Parses scan outputs, identifies exposures. | User invokes via `/ctem-2-discovery` |
| `ctem-3-prioritization/SKILL.md` | Phase 3 logic. Scores and ranks exposures. | User invokes via `/ctem-3-prioritization` |
| `ctem-4-validation/SKILL.md` | Phase 4 logic. Verifies exploitability using three-module approach (reasoning / generation / parsing). | User invokes via `/ctem-4-validation` |
| `ctem-5-mobilization/SKILL.md` | Phase 5 logic. Generates fix plans and tracks remediation. | User invokes via `/ctem-5-mobilization` |
| `ctem-state.md` | Live session state (private, git-ignored). Tracks which phases are done, findings summaries, and backtrack history. Reset from `.ctem/templates/ctem-state.md` when starting a new session (with protection). | AI reads/writes; user can inspect |
| `reports/sessions/TEMPLATE.md` | Session report template. Copied and filled after each CTEM round completes. | AI generates; user can inspect |
| `reports/assets/TEMPLATE.md` | Asset profile template. One per machine, created/updated when all five phases complete. | AI updates; user can inspect |

## What Is Enforced, What Is Guidance, What Needs You

The kit mixes three kinds of rules. Only the first kind is checked by a program; do not rely on the others as controls.

### (a) Enforced by the program

These hold in guarded sessions (the launcher `scripts/ctem-copilot.sh`, or VS Code Agent / `ctem-flow` with Session Target: Copilot, inside a workspace created by `scripts/ctem-init-workspace.py`). The **Code / event** column names the deny reason code or the telemetry event the guard records (`.ctem/telemetry/<run>/telemetry.jsonl`); `—` means it only prints a message.

<!-- enforced-guards:start -->
| Guard | Code / event | What happens | Implemented in |
|-------|------|--------------|----------------|
| Destructive, DoS and privilege commands | `destructive`, `dos`, `privilege` | Always denied (level 4 classes) | `.ctem/hooks/risk_rules.json` `commands` |
| Backup deny list | `deny_tool` | Denied by the hook and by the CLI's `--deny-tool` list (launcher) | `.ctem/hooks/ctem_hooks/policy.py` `deny_tool_match` |
| Unknown tools | `unknown_tool` | Any tool not listed in `risk_rules.json` `tools` is denied | `.ctem/hooks/ctem_hooks/policy.py` `_decide_tool` |
| Shell constructs that cannot be checked | `unparseable` | Pipes into shells, loops, `eval`, command substitution and similar are denied | `.ctem/hooks/ctem_hooks/rules.py` `unparseable` |
| Variables that change command resolution | `dangerous_env` | Denied | `.ctem/hooks/ctem_hooks/rules.py` `dangerous_env` |
| Scope lock | `scope` | A network command whose target or port is outside `.ctem/scope.lock.json`, or whose target cannot be read, is denied; the launcher refuses to start without a lock | `.ctem/hooks/ctem_hooks/scope.py` `extract` |
| Guard files are read-only for the agent | `protected_path`, `operator_only` | Writes to hooks, hook config, `scripts/`, the scope lock, telemetry and `ledger.json`, and running operator-only scripts such as `ctem-scope-lock.py`, are denied | `.ctem/hooks/ctem_hooks/paths.py` `check_write` |
| Writes stay in the workspace | `out_of_bounds_write` | Writes outside the workspace and `/tmp` are denied | `.ctem/hooks/ctem_hooks/paths.py` `check_write` |
| Evidence is append-only | `evidence_append_only` | Overwriting an existing file under `.ctem/evidence/` is denied | `.ctem/hooks/ctem_hooks/paths.py` `evidence_append_only` |
| Secrets are not readable | `sensitive_read` | Reads of SSH keys, cloud credentials, `.env` files and similar are denied | `.ctem/hooks/ctem_hooks/paths.py` `check_read` |
| Plain-language header | — | Scan (L2) and attack/unclassified (L3) commands without a filled `# CTEM-EXPLAIN` header are denied | `.ctem/hooks/ctem_hooks/explain.py` `parse_header` |
| Consent tiers | `grant_recorded` | L2 asks once per class and phase, and the grant is stored only after the CLI recorded your approval; L3 asks every time; grants never carry over to another run or chat session | `.ctem/hooks/ctem_hooks/grants.py` `confirm` |
| Fail closed | `hook_error`, `hook_timeout`, `permission_fallthrough` | A hook error, bad payload, timeout inside the hook budget, a missing `python3`, or a `permissionRequest` that reaches the backstop denies the call | `.ctem/hooks/ctem_hook.py` `_watchdog` |
| Ledger writes | — | `scripts/ctem-ledger.py` refuses any change that introduces a schema, reference, consent, immutability or snapshot-chain problem; `snapshot` runs the phase acceptance and writes nothing if it fails | `scripts/ctem-ledger.py` `save` |
| Ledger feedback after writes | `ledger_validation` | After a tool call changes `ledger.json`, the problems are sent back to the agent (feedback, not a block) | `.ctem/hooks/ctem_hooks/ledger_checks.py` `validate_if_changed` |
| Stop gate | `gate_block`, `gate_override` | When `ctem-state.md` marks Discovery, Validation or Mobilization `completed`, or a new snapshot appears, the agent cannot stop while that phase's acceptance fails; after `CTEM_GATE_RETRIES` (default 2) blocks for the same problems it may stop and `gate_override` is logged | `.ctem/hooks/ctem_hooks/registration_gate.py` `check_on_stop` |
| Always on in a workspace | — | No environment variable or switch turns the hooks off or swaps the risk rules; the kit checkout itself registers no hooks | `.ctem/hooks/ctem_hooks/common.py` `rules_path` |
| Launcher hardening | `session_header` | Refuses blanket-approval flags and `COPILOT_ALLOW_ALL`, pins the reasoning effort, isolates `COPILOT_HOME`, makes guard files read-only, runs the preflight | `scripts/ctem-copilot.sh` `DENY_ARGS` |
<!-- enforced-guards:end -->

The ledger checks prove that references resolve (an evidence file and line range exist, a consent event was recorded and names the same service). They do **not** prove that the cited lines support the claim.

### (b) Guidance only (written in prompts, skills and instructions)

The model is asked to follow these, but no program checks them: the five-phase order when you call skills directly, the backtrack check and the limit of 3 backtracks, the Phase Skip / Override Policy and the Field Completion Policy, the content and layout of `ctem-state.md` (only its `Session ID` row, `Current Phase` row and Phase Status table are read by the hooks), the plain-language disclosure in chat before a consent request, report generation and the asset registry layout, scoring and prioritization method, remediation advice, and the reply language. Source files: `.github/prompts/ctem-flow.prompt.md`, `.github/agents/ctem-flow.agent.md`, `.github/instructions/`, `.github/skills/`.

### (c) Needs human judgment

- Whether you are authorized to assess the target, and what goes into the scope lock.
- Every approval prompt: read the `CTEM-EXPLAIN` text and the command before you approve. Keep VS Code Permissions on **Manual**; auto-approve levels may skip the hook's question.
- Whether evidence actually supports a `verified` or `ruled-out` row (audit a sample), and whether prioritization and remediation advice fit your environment.
- Risk acceptance (`accept-gap`, risk acceptance in Mobilization) and what you share: review ledger rows, evidence and reports before they leave your machine.

## Where Things Are Stored

In the workspace: `ctem-state.md` (session state), `.ctem/ledger.json` and `.ctem/evidence/` (findings and raw scan output), `.ctem/telemetry/` (hook decisions), `reports/sessions/` and `reports/assets/` (reports and asset profiles) are private and git-ignored; `reports/export/` holds the reports you chose to share. Details in [docs/getting-started.md](docs/getting-started.md#6-where-things-are-stored).

## Data Handling

Everything the agent sees, including scan output, service banners and ledger entries, is sent to the Copilot model as part of the conversation. Use the kit only against targets you are authorized to assess, keep the scope lock tight, and treat `.ctem/`, `ctem-state.md` and `reports/` as sensitive: the workspace `.gitignore` keeps the private parts out of a plain `git add`, but `git add -f`, files git already tracks, and copies you make elsewhere are your responsibility. Review a report before you copy it to `reports/export/`.

## Running the Tests

```bash
python3 -m unittest discover -s tests/hooks
```

The same command runs in CI (`.github/workflows/tests.yml`). `tests/hooks/test_docs_consistency.py` fails when this README, the guides or the instructions name a file, command, flag, environment variable or guard that the code does not have.

## Backtracking

Unlike linear workflows, CTEM requires **non-linear phase transitions**. For example, validating an exposure may reveal new attack surfaces that require re-discovery.

### How It Works

- After each phase, `/ctem-flow` performs a **Backtrack Check**
- It compares new findings against previous phase outputs in `ctem-state.md`
- If backtracking is needed, it recommends which phase to return to and why
- The user can also manually request a backtrack at any time
- Maximum **3 backtracks per session** to prevent infinite loops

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

Edit the corresponding `SKILL.md` file under `workspace-template/.github/skills/ctem-<phase>/` in the kit, then run
`scripts/ctem-init-workspace.py --upgrade <workspace>` (paths below are inside `workspace-template/`).

### Adding Reference Materials

Create a `references/` folder inside any skill directory:

```
.github/skills/ctem-4-validation/
├── SKILL.md
└── references/
    ├── attack-path-reasoning.md
    ├── exploit-validation.md
    └── result-analysis.md
```

Reference them from `SKILL.md` using relative links: `[Attack Path Reasoning](./references/attack-path-reasoning.md)`

### Adding Assets / Templates

Create an `assets/` folder inside any skill directory for reusable templates:

```
.github/skills/ctem-5-mobilization/
├── SKILL.md
└── assets/
    └── remediation-report-template.md
```

## License

MIT

