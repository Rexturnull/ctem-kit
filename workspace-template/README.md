# CTEM workspace

This folder was created by ctem-kit's `scripts/ctem-init-workspace.py`. Use it for CTEM assessments only. The hooks in `.github/hooks/ctem.json` check every tool call an agent makes here.

| What | Where | In git |
|------|-------|--------|
| Kit files (hooks, scripts, prompts, agent, skills, instructions, templates) | `.github/`, `.ctem/hooks/`, `.ctem/schema/`, `.ctem/templates/`, `scripts/`, `reports/*/TEMPLATE.md` | yes |
| Private runtime data | `ctem-state.md`, `.ctem/ledger.json`, `.ctem/evidence/`, `.ctem/telemetry/`, `.ctem/scope.lock.json`, `reports/sessions/`, `reports/assets/` | no (ignored) |
| Reports you reviewed and chose to share | `reports/export/` | yes |

To start:

1. Lock the targets you may test: `scripts/ctem-scope-lock.py --target <ip> --ports <ports>`
2. Run `CTEM_AGENT=ctem-flow scripts/ctem-copilot.sh`, or open this folder in VS Code and use the `ctem-flow` agent.

To upgrade the kit files without touching your data: `python3 <ctem-kit>/scripts/ctem-init-workspace.py --upgrade <this folder>`.

Guide: https://github.com/Rexturnull/ctem-kit/blob/master/docs/getting-started.md
