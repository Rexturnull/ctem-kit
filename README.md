# CTEM Kit

A toolkit that automates the **Gartner CTEM (Continuous Threat Exposure Management)** five-phase workflow with GitHub Copilot skills and prompts, plus an optional guard layer for the Copilot CLI (command-review hooks, scope lock, observation–hypothesis ledger).

It is a general-purpose kit: download it, point it at a target you are authorized to assess, and run `/ctem-flow`. It works on any normal Linux or macOS environment; Kali is optional.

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
| Global Rules | `copilot-instructions.md` | Activation gate + minimal CTEM-mode rules (auto-loaded every conversation) |
| Flow Control | `/ctem-flow` (prompt) | Session lifecycle, phase transitions, backtrack checks, report generation |
| Phase Execution | `/ctem-*` (skills) | Independent, phase-specific analysis logic |
| State Governance | `ctem-state-protocol.instructions.md` | Read/write format rules for `ctem-state.md` (auto-loaded when state file is accessed) |
| State & Data | `ctem-state.md` | Single source of truth for session progress |
| Reports | `reports/` | Session reports (`sessions/`) and asset profiles (`assets/`) |

## Quick Start

### Prerequisites

- [GitHub Copilot CLI](https://github.com/github/copilot-cli#installation) (guarded, autonomous sessions), **or** [VS Code](https://code.visualstudio.com/) with GitHub Copilot Chat in Agent mode / the `ctem-flow` agent (same hooks with Session Target: Copilot; Ask and Plan cannot run commands, see [docs/vscode-hooks.md](docs/vscode-hooks.md))
- Python 3.9+ (standard library only), `git`, `bash`
- Optional scanners: `nmap`, `nuclei`

### Install

```bash
git clone https://github.com/Rexturnull/ctem-kit.git my-assessment && cd my-assessment
python3 tests/hooks/test_fault_injection.py     # sanity check
```

### How to Use

#### Option A: Guided Workflow (Recommended)

1. Lock the scope you are authorized to test (CLI mode): `scripts/ctem-scope-lock.py --target 192.0.2.10 --ports 22,80,443`
2. Start a guarded session: `CTEM_AGENT=ctem-flow scripts/ctem-copilot.sh` (or open the folder in VS Code Copilot Chat)
3. Type:
   ```
   /ctem-flow Start a new CTEM session for target 192.0.2.10
   ```
4. The flow controller reads `ctem-state.md`, guides you through all five phases, handles transitions and manages backtracking

**Consent tiers (CLI mode):** read-only and local commands run freely; scans and probes need one approval per phase and category; attacks, exploits, script files and unclassified commands need your approval every time; destructive or DoS commands are always denied. See [docs/getting-started.md](docs/getting-started.md#5-consent-tiers).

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

## Project Structure

```
ctem-kit/
├── .github/
│   ├── copilot-instructions.md          # Activation gate + CTEM-mode global rules
│   ├── instructions/
│   │   └── ctem-state-protocol.instructions.md  # State file read/write format rules
│   ├── prompts/
│   │   └── ctem-flow.prompt.md          # Workflow controller (session lifecycle, backtrack, reports)
│   └── skills/
│       ├── ctem-1-scoping/SKILL.md        # Phase 1: Scoping
│       ├── ctem-2-discovery/SKILL.md      # Phase 2: Discovery
│       ├── ctem-3-prioritization/SKILL.md # Phase 3: Prioritization
│       ├── ctem-4-validation/SKILL.md     # Phase 4: Validation
│       └── ctem-5-mobilization/SKILL.md   # Phase 5: Mobilization
├── reports/
│   ├── README.md                        # Reports directory guide
│   ├── sessions/
│   │   └── TEMPLATE.md                  # Per-session report template
│   └── assets/
│       └── TEMPLATE.md                  # Per-machine asset profile template
├── .ctem/                               # Hooks, ledger schema, scope lock (guard layer for Copilot CLI)
├── scripts/                             # ctem-copilot.sh launcher, ctem-scope-lock.py, ctem-ledger.py
├── tests/hooks/                         # Hook and ledger tests
├── docs/                                # getting-started.md
├── ctem-state.md                        # Session state tracking (AI-managed)
└── README.md                            # This file
```

### File Roles Explained

| File | Role | Who Uses It |
|------|------|-------------|
| `copilot-instructions.md` | Activation gate: CTEM rules only apply when user enters CTEM context. Contains minimal global rules; delegates details to flow and protocol. | AI (auto-loaded) |
| `ctem-state-protocol.instructions.md` | State file format rules: how to read/write `ctem-state.md`, prerequisite checks. Does NOT contain backtrack logic or report timing. | AI (auto-loaded when `ctem-state.md` is accessed) |
| `ctem-flow.prompt.md` | Workflow controller: session lifecycle, phase transitions, backtrack checks, session start protection, and report generation. Single entry point. | User invokes via `/ctem-flow` |
| `ctem-1-scoping/SKILL.md` | Phase 1 logic. Defines scope, inventories assets, maps attack surface. | User invokes via `/ctem-1-scoping` |
| `ctem-2-discovery/SKILL.md` | Phase 2 logic. Parses scan outputs, identifies exposures. | User invokes via `/ctem-2-discovery` |
| `ctem-3-prioritization/SKILL.md` | Phase 3 logic. Scores and ranks exposures. | User invokes via `/ctem-3-prioritization` |
| `ctem-4-validation/SKILL.md` | Phase 4 logic. Verifies exploitability using three-module approach (reasoning / generation / parsing). | User invokes via `/ctem-4-validation` |
| `ctem-5-mobilization/SKILL.md` | Phase 5 logic. Generates fix plans and tracks remediation. | User invokes via `/ctem-5-mobilization` |
| `ctem-state.md` | Live session state. Tracks which phases are done, findings summaries, and backtrack history. Reset when starting a new session (with protection). | AI reads/writes; user can inspect |
| `reports/sessions/TEMPLATE.md` | Session report template. Copied and filled after each CTEM round completes. | AI generates; user can inspect |
| `reports/assets/TEMPLATE.md` | Asset profile template. One per machine, created/updated when all five phases complete. | AI updates; user can inspect |

## Where Things Are Stored

`ctem-state.md` (session state), `.ctem/ledger.json` and `.ctem/evidence/` (findings and raw scan output, git-ignored), `.ctem/telemetry/` (hook decisions, git-ignored), `reports/sessions/` and `reports/assets/` (reports and asset profiles). Details in [docs/getting-started.md](docs/getting-started.md#6-where-things-are-stored).

## Data Handling

Everything the agent sees, including scan output, service banners and ledger entries, is sent to the Copilot model as part of the conversation. Use the kit only against targets you are authorized to assess, keep the scope lock tight, and treat `.ctem/`, `ctem-state.md` and `reports/` as sensitive: they are git-ignored where they hold target data, but you are responsible for not committing or sharing them.

## Running the Tests

```bash
for t in tests/hooks/test_*.py; do python3 "$t" || break; done
```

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

Edit the corresponding `SKILL.md` file under `.github/skills/ctem-<phase>/`. Each skill marked with `<!-- TODO -->` is a placeholder ready for full prompt implementation.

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

