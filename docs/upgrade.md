# Upgrading a workspace

`scripts/ctem-init-workspace.py` creates and upgrades CTEM workspaces. It never deletes a file and never touches private runtime data (`ctem-state.md`, `.ctem/ledger.json*`, `.ctem/evidence/`, `.ctem/telemetry/`, `.ctem/scope.lock.json`, `reports/sessions/`, `reports/assets/`). Run it with `--dry-run` first to see what it would do.

## Upgrade a workspace

```bash
git -C ctem-kit pull
python3 ctem-kit/scripts/ctem-init-workspace.py --upgrade ~/ctem/my-assessment --dry-run
python3 ctem-kit/scripts/ctem-init-workspace.py --upgrade ~/ctem/my-assessment
```

Stop any running sessions first. The upgrade:

- copies every kit file (hooks, risk rules, schema, scripts, prompts, agent, skills, instructions, templates). If a kit file in your workspace is different, the old copy is saved first to `.ctem/upgrade-backup/<time>/` (ignored by git), so your own edits are kept;
- adds a blank `ctem-state.md` only if the workspace has none;
- adds missing lines to `.gitignore` and keeps your own lines;
- records the kit commit it came from in `.ctem/workspace.json`;
- warns you if git already tracks private runtime files (see below).

## Start a new workspace with the data of an existing one

```bash
python3 ctem-kit/scripts/ctem-init-workspace.py ~/ctem/new-assessment --import-from ~/ctem/my-assessment
```

This copies `ctem-state.md`, the ledger, evidence, telemetry, the scope lock and reports into the new workspace. The source folder is not changed.

After an upgrade or import, check the result inside the workspace:

```bash
python3 .ctem/hooks/ctem_hook.py --selfcheck
python3 scripts/ctem-ledger.py check
```

## Private files that git already tracks

`.gitignore` does not hide files that git already tracks (for example a `ctem-state.md` you committed by hand). The upgrade lists them. To stop tracking them but keep the files on disk:

```bash
git rm --cached ctem-state.md      # and any other file the upgrade listed
git commit -m "Stop tracking private CTEM runtime data"
```

Earlier commits contain those files, so treat that history as sensitive.

## Consent records from earlier runs

A consent or override reference is accepted from an earlier launcher run only if the telemetry record carries the same assessment Session ID. A record without that Session ID counts only during the launcher run that wrote it. An earlier approval never authorizes a new command.
