# Upgrading a workspace

`scripts/ctem-init-workspace.py` creates and upgrades CTEM workspaces. It never deletes a file and never
touches private runtime data (`ctem-state.md`, `.ctem/ledger.json*`, `.ctem/evidence/`, `.ctem/telemetry/`,
`.ctem/scope.lock.json`, `reports/sessions/`, `reports/assets/`). Run `--dry-run` first to see what it would do.

## Upgrade a workspace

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
- records the kit commit it came from in `.ctem/workspace.json`;
- warns when git already tracks private runtime files (see below).

## Start a new workspace with the data of an existing one

```bash
python3 ctem-kit/scripts/ctem-init-workspace.py ~/ctem/new-assessment --import-from ~/ctem/my-assessment
```

This copies `ctem-state.md`, the ledger, evidence, telemetry, the scope lock and reports into the new workspace and
leaves the source folder unchanged.

After an upgrade or import, check the result inside the workspace:

```bash
python3 .ctem/hooks/ctem_hook.py --selfcheck
python3 scripts/ctem-ledger.py check
```

## Private files that git already tracks

`.gitignore` does not hide files git already tracks (for example `ctem-state.md` committed by hand). The upgrade lists
them; to stop tracking them while keeping the files on disk:

```bash
git rm --cached ctem-state.md      # and any other file the upgrade listed
git commit -m "Stop tracking private CTEM runtime data"
```

Earlier commits still contain those files; treat that history as sensitive.

## Consent records from earlier runs

Consent and override references are resolved across launcher runs only for telemetry records stamped with the same
assessment Session ID. Records without that stamp count only while their own launcher run is still the current run, and
are never accepted from an earlier run. Old grants never authorize new commands.
