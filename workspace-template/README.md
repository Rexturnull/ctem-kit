# CTEM workspace

Created by ctem-kit's `scripts/ctem-init-workspace.py`. Use this folder for CTEM assessments only: the hooks in
`.github/hooks/ctem.json` review every tool call an agent makes here.

| What | Where | In git |
|------|-------|--------|
| Kit files (hooks, scripts, prompts, agent, skills, instructions, templates) | `.github/`, `.ctem/hooks/`, `.ctem/schema/`, `.ctem/templates/`, `scripts/`, `reports/*/TEMPLATE.md` | yes |
| Private runtime data | `ctem-state.md`, `.ctem/ledger.json`, `.ctem/evidence/`, `.ctem/telemetry/`, `.ctem/scope.lock.json`, `reports/sessions/`, `reports/assets/` | no (ignored) |
| Reports you reviewed and chose to share | `reports/export/` | yes |

Start: `scripts/ctem-scope-lock.py --target <ip> --ports <ports>`, then `CTEM_AGENT=ctem-flow scripts/ctem-copilot.sh`
(or open this folder in VS Code and use the `ctem-flow` agent). Upgrade the kit files without touching your data:
`python3 <ctem-kit>/scripts/ctem-init-workspace.py --upgrade <this folder>`.
Guide: https://github.com/Rexturnull/ctem-kit/blob/master/docs/getting-started.md
