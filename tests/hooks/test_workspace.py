"""Workspace installer tests (offline, synthetic data only): scripts/ctem-init-workspace.py creates a dedicated workspace
where the guards are active, upgrades an old-layout workspace without touching its data, and the workspace .gitignore keeps
private runtime data out of a plain `git add`.
Run: python3 -m unittest discover -s tests/hooks -p test_workspace.py
"""
import glob
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
INIT = os.path.join(REPO, "scripts", "ctem-init-workspace.py")
TEMPLATE = os.path.join(REPO, "workspace-template")
LEGACY_RULE = "所有的回覆請用繁體中文進行回覆\n"
PRIVATE_FILES = ("ctem-state.md", ".ctem/ledger.json", ".ctem/ledger.json.lock", ".ctem/evidence/scan1.txt",
                 ".ctem/telemetry/run-A/telemetry.jsonl", ".ctem/scope.lock.json", "reports/sessions/2026-01-01-S-007.md",
                 "reports/sessions/S-006.ledger.json", "reports/assets/192.0.2.5.md")
STATE = ("# CTEM Session State\n\n| Field | Value |\n|-------|-------|\n| Session ID | S-007 |\n| Current Phase | Discovery |\n\n"
         "| # | Phase | Status | Key Findings Summary | Last Updated |\n|---|---|---|---|---|\n"
         "| 1 | Scoping | completed | — | — |\n| 2 | Discovery | in_progress | — | — |\n")


def clean_env(**extra):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("CTEM_", "COPILOT_"))}
    e.update(extra)
    return e


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def git(ws, *args):
    return subprocess.run(["git", "-C", ws, "-c", "user.name=t", "-c", "user.email=t@example.test"] + list(args),
                          capture_output=True, text=True)


class WorkspaceCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ctem-ws-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def init(self, *args, ok=True):
        p = subprocess.run([sys.executable, INIT] + list(args), capture_output=True, text=True, env=clean_env())
        if ok:
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        else:
            self.assertNotEqual(p.returncode, 0, p.stdout)
        return p

    def run_in(self, ws, cmd, stdin=None, **env):
        return subprocess.run(cmd, cwd=ws, input=stdin, capture_output=True, text=True,
                              env=clean_env(CTEM_RUN_DIR=os.path.join(ws, ".ctem", "telemetry", "test-run"), **env), timeout=60)

    def assert_guarded(self, ws):
        """The workspace's own copies: selfcheck passes and the hook denies a destructive command."""
        p = self.run_in(ws, [sys.executable, ".ctem/hooks/ctem_hook.py", "--selfcheck", "--vscode"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        pay = {"sessionId": "s1", "toolCallId": "c1", "toolName": "bash", "toolArgs": {"command": "rm -rf x"}, "cwd": ws}
        p = self.run_in(ws, ["bash", ".ctem/hooks/run_hook.sh", "pre"], json.dumps(pay))
        self.assertEqual(json.loads(p.stdout)["permissionDecision"], "deny", p.stderr)
        pay.update(toolCallId="c2", toolArgs={"command": "ls"})
        p = self.run_in(ws, ["bash", ".ctem/hooks/run_hook.sh", "pre"], json.dumps(pay))
        self.assertEqual(json.loads(p.stdout)["permissionDecision"], "allow", p.stderr)

    def lock_scope(self, ws):
        p = self.run_in(ws, [sys.executable, "scripts/ctem-scope-lock.py", "--target", "192.0.2.5", "--ports", "22",
                             "--session-id", "S-007"])
        self.assertEqual(p.returncode, 0, p.stderr)

    def kit_files(self):
        """Workspace-relative paths of every file the installer manages."""
        out = set()
        for base, rels in ((REPO, (".ctem/hooks", ".ctem/schema")), (TEMPLATE, (".",))):
            for rel in rels:
                for d, dirs, files in os.walk(os.path.join(base, rel)):
                    dirs[:] = [x for x in dirs if x != "__pycache__"]
                    out |= set(os.path.relpath(os.path.join(d, f), base) for f in files
                               if not f.endswith(".pyc") and f != ".DS_Store" and ".zh-TW." not in f)
        out |= {"scripts/ctem-copilot.sh", "scripts/ctem-ledger.py", "scripts/ctem-scope-lock.py"}
        return out - {".gitignore"}

    def source_of(self, rel):
        p = os.path.join(TEMPLATE, rel)
        return p if os.path.exists(p) else os.path.join(REPO, rel)

    def make_old_layout(self, ws):
        """A workspace in the pre-template layout: a copy of the kit with everything at the root, live data inside,
        an older hook wrapper, the global language rule, the old .gitignore, and launcher-hardened guard files."""
        for rel in self.kit_files():
            if rel.startswith(".ctem/templates/") or rel.startswith("reports/export/") or rel in ("README.md",):
                continue  # did not exist in the old layout
            dst = os.path.join(ws, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(self.source_of(rel), dst)
        with open(os.path.join(ws, ".ctem", "hooks", "run_hook.sh"), "a") as f:
            f.write("# older wrapper\n")
        write(os.path.join(ws, ".github", "copilot-instructions.md"), LEGACY_RULE)
        write(os.path.join(ws, ".gitignore"), "*.zh-TW.*\n.ctem/telemetry/\n.ctem/scope.lock.json\n.ctem/ledger.json\n"
              ".ctem/ledger.json.*\n.ctem/evidence/\nreports/sessions/*\n!reports/sessions/TEMPLATE.md\nmy-notes/\n")
        write(os.path.join(ws, "ctem-state.md"), STATE)
        write(os.path.join(ws, ".ctem", "evidence", "scan1.txt"), "PORT STATE\n22/tcp open ssh\n")
        self.lock_scope(ws)
        p = self.run_in(ws, [sys.executable, "scripts/ctem-ledger.py", "init", "--session", "S-007", "--host", "192.0.2.5"])
        self.assertEqual(p.returncode, 0, p.stderr)
        write(os.path.join(ws, ".ctem", "ledger.json.lock"), "")
        write(os.path.join(ws, ".ctem", "telemetry", "run-A", "telemetry.jsonl"), '{"event": "pre_decision", "epochMs": 1}\n')
        write(os.path.join(ws, "reports", "sessions", "2026-01-01-S-007.md"), "# report about 192.0.2.5\n")
        write(os.path.join(ws, "reports", "sessions", "S-006.ledger.json"), "{}\n")
        write(os.path.join(ws, "reports", "assets", "192.0.2.5.md"), "# asset 192.0.2.5\n")
        for rel in (".ctem/hooks/risk_rules.json", ".ctem/hooks/run_hook.sh", ".github/hooks/ctem.json", ".ctem/scope.lock.json"):
            os.chmod(os.path.join(ws, rel), 0o444)
        self.assertEqual(git(ws, "init", "-q").returncode, 0)
        git(ws, "add", "-A")
        git(ws, "add", "-f", "ctem-state.md", "reports/assets/192.0.2.5.md")  # tracked by the old layout
        self.assertEqual(git(ws, "commit", "-qm", "old").returncode, 0)


class FreshWorkspace(WorkspaceCase):
    def test_fresh_workspace_has_the_kit_and_is_guarded(self):
        ws = os.path.join(self.tmp, "assessment")
        self.init(ws)
        for rel in self.kit_files():
            self.assertEqual(sha(os.path.join(ws, rel)), sha(self.source_of(rel)), rel)
        self.assertFalse(glob.glob(os.path.join(ws, "**", "*.zh-TW.*"), recursive=True))
        with open(os.path.join(ws, "ctem-state.md")) as f, open(os.path.join(TEMPLATE, ".ctem", "templates", "ctem-state.md")) as g:
            self.assertEqual(f.read(), g.read())
        with open(os.path.join(ws, ".ctem", "workspace.json")) as f:
            self.assertEqual(json.load(f)["layout"], 2)
        self.assertTrue(os.access(os.path.join(ws, "scripts", "ctem-copilot.sh"), os.X_OK))
        self.lock_scope(ws)
        self.assert_guarded(ws)
        p = self.run_in(ws, [sys.executable, "scripts/ctem-ledger.py", "init", "--session", "S-001", "--host", "192.0.2.5"])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(os.path.exists(os.path.join(ws, ".ctem", "ledger.json")))

    def test_plain_git_add_skips_private_runtime_data(self):
        ws = os.path.join(self.tmp, "assessment")
        self.init(ws)
        for rel in PRIVATE_FILES + (".ctem/upgrade-backup/x/run_hook.sh",):
            if not os.path.exists(os.path.join(ws, rel)):
                write(os.path.join(ws, rel), "target data\n")
        write(os.path.join(ws, "reports", "export", "shared.md"), "reviewed report\n")
        self.assertEqual(git(ws, "init", "-q").returncode, 0)
        self.assertEqual(git(ws, "add", ".").returncode, 0)
        staged = set(git(ws, "ls-files").stdout.split())
        for rel in PRIVATE_FILES:
            self.assertNotIn(rel, staged)
            p = git(ws, "check-ignore", "-v", rel)
            self.assertEqual(p.returncode, 0, rel)
            self.assertTrue(p.stdout.startswith(".gitignore:"), p.stdout)
        for rel in ("reports/export/shared.md", "reports/sessions/TEMPLATE.md", "reports/assets/TEMPLATE.md",
                    ".github/hooks/ctem.json", ".ctem/templates/ctem-state.md", "scripts/ctem-ledger.py", ".ctem/workspace.json"):
            self.assertIn(rel, staged)

    def test_refusals(self):
        busy = os.path.join(self.tmp, "busy")
        write(os.path.join(busy, "app.py"), "print(1)\n")
        self.assertIn("not empty", self.init(busy, ok=False).stderr)
        self.assertIn("source checkout", self.init(os.path.join(REPO, "ws"), ok=False).stderr)
        self.assertFalse(os.path.exists(os.path.join(REPO, "ws")))
        self.init("--upgrade", REPO, ok=False)
        self.assertIn("does not look like a CTEM workspace", self.init("--upgrade", busy, ok=False).stderr)
        self.assertEqual(os.listdir(busy), ["app.py"])

    def test_reply_language_rule_is_scoped_to_ctem(self):
        global_files = [os.path.join(TEMPLATE, ".github", "copilot-instructions.md")]
        for p in glob.glob(os.path.join(TEMPLATE, ".github", "instructions", "*.instructions.md")):
            with open(p, encoding="utf-8") as f:
                if 'applyTo: "**"' in f.read():
                    global_files.append(p)
        for p in global_files:
            with open(p, encoding="utf-8") as f:
                self.assertNotIn("language the user writes in", f.read(), p)
        scoped = glob.glob(os.path.join(TEMPLATE, ".github", "skills", "ctem-*", "SKILL.md")) + [
            os.path.join(TEMPLATE, ".github", "agents", "ctem-flow.agent.md"),
            os.path.join(TEMPLATE, ".github", "prompts", "ctem-flow.prompt.md")]
        for p in scoped:
            with open(p, encoding="utf-8") as f:
                self.assertIn("language the user writes in", f.read(), p)


class Upgrade(WorkspaceCase):
    def test_old_layout_keeps_working_with_data_intact(self):
        ws = os.path.join(self.tmp, "old")
        os.makedirs(ws)
        self.make_old_layout(ws)
        before = {rel: sha(os.path.join(ws, rel)) for rel in PRIVATE_FILES}
        modes = {rel: stat.S_IMODE(os.stat(os.path.join(ws, rel)).st_mode) for rel in PRIVATE_FILES}
        p = self.init("--upgrade", ws)
        self.assertIn("WARNING: git already tracks private runtime files", p.stdout)
        self.assertIn("ctem-state.md", p.stdout)
        for rel, h in before.items():
            self.assertEqual(sha(os.path.join(ws, rel)), h, rel)
            self.assertEqual(stat.S_IMODE(os.stat(os.path.join(ws, rel)).st_mode), modes[rel], rel)
        for rel in self.kit_files():
            self.assertEqual(sha(os.path.join(ws, rel)), sha(self.source_of(rel)), rel)
        backups = glob.glob(os.path.join(ws, ".ctem", "upgrade-backup", "*"))
        self.assertEqual(len(backups), 1)
        with open(os.path.join(backups[0], ".github", "copilot-instructions.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), LEGACY_RULE)
        with open(os.path.join(backups[0], ".ctem", "hooks", "run_hook.sh")) as f:
            self.assertIn("# older wrapper", f.read())
        with open(os.path.join(ws, ".gitignore")) as f:
            gi = f.read()
        self.assertTrue(gi.startswith("*.zh-TW.*\n.ctem/telemetry/\n"))
        self.assertIn("my-notes/", gi)
        for rel in ("reports/assets/new-host.md", ".ctem/upgrade-backup/x", "ctem-state.md"):
            self.assertEqual(git(ws, "check-ignore", "--no-index", "-q", rel).returncode, 0, rel)
        self.assertNotEqual(git(ws, "check-ignore", "--no-index", "-q", "reports/assets/TEMPLATE.md").returncode, 0)
        # data and guards work after the upgrade
        self.assert_guarded(ws)
        p = self.run_in(ws, [sys.executable, "scripts/ctem-ledger.py", "check"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        # a second upgrade changes nothing
        again = self.init("--upgrade", ws).stdout
        self.assertIn(" 0 added, 0 replaced", again)
        self.assertIn(".gitignore unchanged", again)
        self.assertEqual(len(glob.glob(os.path.join(ws, ".ctem", "upgrade-backup", "*"))), 1)

    def test_import_into_a_new_workspace_copies_data_and_leaves_the_old_one(self):
        old = os.path.join(self.tmp, "old")
        os.makedirs(old)
        self.make_old_layout(old)
        listing = sorted(os.path.relpath(os.path.join(d, f), old) for d, _x, fs in os.walk(old) for f in fs)
        before = {rel: sha(os.path.join(old, rel)) for rel in PRIVATE_FILES}
        new = os.path.join(self.tmp, "new")
        self.init(new, "--import-from", old)
        self.assertEqual(sorted(os.path.relpath(os.path.join(d, f), old) for d, _x, fs in os.walk(old) for f in fs), listing)
        for rel, h in before.items():
            self.assertEqual(sha(os.path.join(old, rel)), h, rel)
            self.assertEqual(sha(os.path.join(new, rel)), h, rel)
        self.assert_guarded(new)
        p = self.run_in(new, [sys.executable, "scripts/ctem-ledger.py", "check"])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main()
