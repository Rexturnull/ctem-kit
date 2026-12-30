# Upgrading a workspace

`scripts/ctem-init-workspace.py` creates, upgrades and migrates CTEM workspaces. It never deletes a file and never
touches private runtime data (`ctem-state.md`, `.ctem/ledger.json*`, `.ctem/evidence/`, `.ctem/telemetry/`,
`.ctem/scope.lock.json`, `reports/sessions/`, `reports/assets/`). Run `--dry-run` first to see what it would do.

## Upgrade a workspace to a newer kit

```bash
git -C ctem-kit pull
python3 ctem-kit/scripts/ctem-init-workspace.py --upgrade ~/ctem/my-assessment --dry-run
python3 ctem-kit/scripts/ctem-init-workspace.py --upgrade ~/ctem/my-assessment
```

Stop running sessions first. The upgrade:

- copies every kit file (hooks, risk rules, schema, scripts, prompts, agent, skills, instructions, templates);
  a kit file that differs is first saved to `.ctem/upgrade-backup/<time>/` (git-ignored), so local edits are kept;
- adds a blank `ctem-state.md` only if the workspace has none;
- appends missing lines to `.gitignore` and keeps your own lines;
- updates `.ctem/workspace.json` with the kit version;
- warns when git already tracks private runtime files (see below).

## Workspaces in the old layout

Before the workspace template existed, the kit was cloned and used directly as the workspace (`.github/hooks/`,
prompts and skills at the root of the kit clone, `ctem-state.md` at its root). Two ways to move on:

1. **Upgrade in place** (a copy of the old layout, or an old clone you no longer pull into):
   `python3 ctem-kit/scripts/ctem-init-workspace.py --upgrade <old-folder>`. Data stays where it is; the guards stay
   active. Files that are no longer part of the kit (for example `tests/`) are left untouched.
2. **New workspace with the old data** (recommended when the old folder is a kit clone you keep pulling, because the
   kit itself no longer registers hooks after a pull):
   `python3 ctem-kit/scripts/ctem-init-workspace.py ~/ctem/my-assessment --import-from <old-folder>`.
   This copies `ctem-state.md`, the ledger, evidence, telemetry, the scope lock and reports into the new workspace and
   leaves the old folder unchanged.

Either way, check the result inside the workspace:

```bash
python3 .ctem/hooks/ctem_hook.py --selfcheck
python3 scripts/ctem-ledger.py check
```

## Private files that git already tracks

`.gitignore` does not hide files git already tracks (in the old layout `ctem-state.md` was tracked). The upgrade lists
them; to stop tracking them while keeping the files on disk:

```bash
git rm --cached ctem-state.md      # and any other file the upgrade listed
git commit -m "Stop tracking private CTEM runtime data"
```

Earlier commits still contain those files; treat that history as sensitive.

## Consent records from earlier runs

Consent and override references are resolved across launcher runs only for telemetry records stamped with the same
assessment Session ID. Records written by older kit versions carry no stamp: they count only while that same launcher run is
still the current run, and are never accepted from an earlier run. Old grants never authorize new commands.
