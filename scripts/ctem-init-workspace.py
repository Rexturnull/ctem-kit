#!/usr/bin/env python3
"""Create or upgrade a dedicated CTEM workspace from this ctem-kit checkout (stdlib only, Python 3.9+).

  python3 scripts/ctem-init-workspace.py <dir>                      create a new workspace (dir must be new or empty)
  python3 scripts/ctem-init-workspace.py <dir> --import-from <old>  ... and copy the private data of an existing workspace
  python3 scripts/ctem-init-workspace.py --upgrade <dir>            update the kit files of an existing workspace

The kit source is the single source of truth: the hooks (.ctem/hooks), the ledger schema (.ctem/schema) and the
scripts (scripts/ctem-copilot.sh, ctem-ledger.py, ctem-scope-lock.py) are copied from it, and the user-facing workspace
files (hook config, prompts, agent, instructions, skills, templates, .gitignore) from workspace-template/. The guards
are active only in a workspace; this checkout has no hook config of its own.

Upgrade never deletes anything and never touches private runtime data (ctem-state.md, the ledger, evidence, telemetry,
the scope lock, reports/sessions, reports/assets). A kit file that differs from the new version is copied to
.ctem/upgrade-backup/<time>/ before it is replaced; .gitignore only gets missing lines appended.
"""
import argparse
import datetime
import filecmp
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
TEMPLATE = KIT / "workspace-template"
KIT_PATHS = (".ctem/hooks", ".ctem/schema", "scripts/ctem-copilot.sh", "scripts/ctem-ledger.py", "scripts/ctem-scope-lock.py")
SEEDS = {"ctem-state.md": ".ctem/templates/ctem-state.md"}
MERGED = ".gitignore"
PRIVATE = ("ctem-state.md", ".ctem/ledger.json*", ".ctem/evidence", ".ctem/telemetry", ".ctem/scope.lock.json",
           "reports/sessions", "reports/assets")
MARKER = ".ctem/workspace.json"
LAYOUT = 2


class Fail(Exception):
    pass


def skipped(name):
    return name in ("__pycache__", ".DS_Store") or name.endswith(".pyc") or ".zh-TW." in name


def walk(base, rel):
    """(source file, workspace-relative path) for a kit file or directory."""
    src = base / rel
    if src.is_file():
        yield src, rel
        return
    for d, dirs, files in os.walk(src):
        dirs[:] = sorted(x for x in dirs if not skipped(x))
        for f in sorted(files):
            if not skipped(f):
                p = Path(d) / f
                yield p, p.relative_to(base).as_posix()


def kit_files():
    out = {}
    for rel in KIT_PATHS:
        for src, r in walk(KIT, rel):
            out[r] = src
    for src, r in walk(TEMPLATE, "."):
        r = r[2:] if r.startswith("./") else r
        if r != MERGED:
            out[r] = src
    return out


def kit_version():
    try:
        rev = subprocess.run(["git", "-C", str(KIT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                             check=True).stdout.strip()
        return rev or "unknown"
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def inside(a, b):
    try:
        a.relative_to(b)
        return True
    except ValueError:
        return False


def check_target(ws):
    if inside(ws, KIT) or inside(KIT, ws):
        raise Fail("%s overlaps the ctem-kit source checkout %s; create the workspace in its own folder" % (ws, KIT))


def copy_file(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and not os.access(dst, os.W_OK):
        # the launcher makes guard files read-only during a session; the operator's upgrade may replace them
        dst.chmod(dst.stat().st_mode | stat.S_IWUSR)
    shutil.copy2(src, dst)


def _norm(line):
    line = line.strip()
    neg = line.startswith("!")
    return ("!" if neg else "") + line.lstrip("!").lstrip("/")


def merge_gitignore(ws, dry):
    tpl = (TEMPLATE / MERGED).read_text(encoding="utf-8").splitlines()
    dst = ws / MERGED
    if not dst.exists():
        if not dry:
            dst.write_text("\n".join(tpl) + "\n", encoding="utf-8")
        return "created"
    have = set(_norm(l) for l in dst.read_text(encoding="utf-8").splitlines() if l.strip() and not l.lstrip().startswith("#"))
    rules = [l for l in tpl if l.strip() and not l.startswith("#")]
    missing = []
    for i, l in enumerate(rules):
        if _norm(l) in have:
            continue
        if l.startswith("!") and i and rules[i - 1] not in missing:
            missing.append(rules[i - 1])  # an exception only works after its ignore rule
        missing.append(l)
    if missing and not dry:
        text = dst.read_text(encoding="utf-8")
        sep = "\n" if text and not text.endswith("\n") else ""
        dst.write_text(text + sep + "\n# Added by ctem-init-workspace.py: private CTEM runtime data stays out of git.\n"
                       + "\n".join(missing) + "\n", encoding="utf-8")
    return "appended %d line(s)" % len(missing) if missing else "unchanged"


def write_marker(ws, created, dry):
    p = ws / MARKER
    old = {}
    if p.exists():
        try:
            old = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            old = {}
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    data = {"kit": "ctem-kit", "layout": LAYOUT, "kitVersion": kit_version(),
            "createdAt": old.get("createdAt") or (now if created else None), "updatedAt": now}
    if not dry:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")


def install(ws, dry, backup_dir=None):
    added, updated, same, backed = [], [], [], []
    for rel, src in sorted(kit_files().items()):
        dst = ws / rel
        if dst.exists() and dst.is_file() and filecmp.cmp(src, dst, shallow=False):
            same.append(rel)
            continue
        if dst.exists():
            if not dst.is_file():
                raise Fail("%s is not a file; move it away and re-run" % dst)
            if backup_dir is not None and not dry:
                b = backup_dir / rel
                b.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dst, b)
            backed.append(rel)
            updated.append(rel)
        else:
            added.append(rel)
        if not dry:
            copy_file(src, dst)
    for rel, tpl in SEEDS.items():
        if not (ws / rel).exists():
            added.append(rel)
            if not dry:
                copy_file(TEMPLATE / tpl, ws / rel)
    return added, updated, same, backed


def copy_private(src_ws, ws, dry):
    """Copy private runtime data into a new workspace; the source is only read."""
    copied = []
    for rel in private_paths(src_ws):
        for f, r in walk(src_ws, rel):
            dst = ws / r
            if r.endswith("/TEMPLATE.md") or f.is_symlink():
                continue
            if dst.exists() and r not in SEEDS and not filecmp.cmp(f, dst, shallow=False):
                raise Fail("%s already exists in the new workspace; refusing to overwrite it" % dst)
            copied.append(r)
            if not dry:
                dst.parent.mkdir(parents=True, exist_ok=True)
                if dst.exists():
                    dst.chmod(dst.stat().st_mode | stat.S_IWUSR)
                shutil.copy2(f, dst)
                dst.chmod(dst.stat().st_mode | stat.S_IWUSR)
    return copied


def private_paths(ws):
    """Existing private runtime paths (files or folders), relative to the workspace."""
    return sorted(p.relative_to(ws).as_posix() for pat in PRIVATE for p in ws.glob(pat))


def tracked_private(ws):
    paths = private_paths(ws)
    if not paths or not (ws / ".git").exists():
        return []
    try:
        out = subprocess.run(["git", "-C", str(ws), "ls-files", "--"] + paths, capture_output=True, text=True,
                             check=True).stdout.split("\n")
    except (OSError, subprocess.CalledProcessError):
        return []
    return [f for f in out if f and not f.endswith("/TEMPLATE.md")]


def looks_like_workspace(ws):
    return any((ws / p).exists() for p in (".github/hooks/ctem.json", ".ctem/hooks/ctem_hook.py", MARKER))


def create(ws, import_from, dry):
    check_target(ws)
    if ws.exists() and any(ws.iterdir()):
        raise Fail("%s is not empty. Use --upgrade for an existing CTEM workspace, or pick a new folder "
                   "(ctem-kit is not installed into existing projects; see docs/getting-started.md)" % ws)
    if import_from is not None:
        import_from = import_from.resolve()
        if not looks_like_workspace(import_from) and not (import_from / "ctem-state.md").exists():
            raise Fail("%s does not look like a CTEM workspace (no hook config, hook code or ctem-state.md)" % import_from)
    if not dry:
        ws.mkdir(parents=True, exist_ok=True)
    added, _u, _s, _b = install(ws, dry)
    gi = merge_gitignore(ws, dry)
    copied = []
    if import_from is not None:
        copied = copy_private(import_from, ws, dry)
    write_marker(ws, True, dry)
    print("%s workspace %s: %d kit files, .gitignore %s%s" % ("would create" if dry else "created", ws, len(added), gi,
          ", %d private file(s) imported from %s (source left unchanged)" % (len(copied), import_from) if import_from else ""))
    print("next: cd %s && git init (optional) && scripts/ctem-scope-lock.py --help" % ws)
    return 0


def upgrade(ws, dry):
    check_target(ws)
    if (ws / "workspace-template").is_dir() and (ws / "scripts" / "ctem-init-workspace.py").exists():
        raise Fail("%s is a ctem-kit source checkout, not a workspace; create a workspace with: %s <dir>" % (ws, sys.argv[0]))
    if not ws.is_dir() or not looks_like_workspace(ws):
        raise Fail("%s does not look like a CTEM workspace (no .github/hooks/ctem.json, .ctem/hooks or %s)" % (ws, MARKER))
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = ws / ".ctem" / "upgrade-backup" / stamp
    added, updated, same, backed = install(ws, dry, backup)
    gi = merge_gitignore(ws, dry)
    write_marker(ws, False, dry)
    verb = "would update" if dry else "upgraded"
    print("%s %s: %d added, %d replaced, %d unchanged; .gitignore %s" % (verb, ws, len(added), len(updated), len(same), gi))
    if backed:
        print("previous versions of replaced kit files: %s" % backup.relative_to(ws))
    print("private data left as is: %s" % (", ".join(private_paths(ws)) or "none"))
    tracked = tracked_private(ws)
    if tracked:
        print("WARNING: git already tracks private runtime files; .gitignore cannot hide them. To stop tracking them "
              "(the files stay on disk): git rm --cached -r -- <path>")
        for f in tracked:
            print("  " + f)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ctem-init-workspace", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("workspace", help="workspace folder to create, or to upgrade with --upgrade")
    ap.add_argument("--upgrade", action="store_true", help="update the kit files of an existing workspace; keeps all data")
    ap.add_argument("--import-from", type=Path, help="with a new workspace: copy ctem-state.md, ledger, evidence, telemetry, "
                    "scope lock and reports from this existing workspace (the source is not changed)")
    ap.add_argument("--dry-run", action="store_true", help="print what would change without writing anything")
    a = ap.parse_args(argv)
    ws = Path(a.workspace).expanduser().resolve()
    try:
        if a.upgrade:
            if a.import_from:
                raise Fail("--import-from is for a new workspace; --upgrade keeps the data already in place")
            return upgrade(ws, a.dry_run)
        return create(ws, a.import_from, a.dry_run)
    except Fail as e:
        print("ctem-init-workspace: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
