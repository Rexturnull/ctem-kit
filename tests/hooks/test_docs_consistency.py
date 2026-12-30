"""Doc drift checks (offline, stdlib only): the docs may only name files, commands, flags, environment variables and
guards that exist, and the enforced-guard table in the READMEs must match the hook code.
Run: python3 -m unittest discover -s tests/hooks -p test_docs_consistency.py
"""
import glob
import json
import os
import re
import subprocess
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HOOKS = os.path.join(REPO, ".ctem", "hooks")
TEMPLATE = "workspace-template"
USER_DOCS = ["README.md", "README.zh-TW.md", "docs/getting-started.md", "docs/vscode-hooks.md", "docs/upgrade.md",
             ".ctem/hooks/README.md", TEMPLATE + "/README.md", TEMPLATE + "/reports/README.md",
             TEMPLATE + "/reports/export/README.md"]
PATH_PREFIXES = (".github/", ".ctem/", "scripts/", "docs/", "tests/", "reports/")
# Paths that the docs name as locations of other tools (VS Code settings), not as files of this kit.
EXTERNAL = {".github/copilot/settings.json"}
# Written into a workspace by scripts/ctem-init-workspace.py (MARKER), so it is not a file of the kit checkout.
GENERATED = {".ctem/workspace.json"}
FENCE = re.compile(r"^```.*?^```", re.M | re.S)
TICK = re.compile(r"`([^`\n]+)`")
LINK = re.compile(r"\]\(([^)\s]+)\)")


def read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as f:
        return f.read()


def tracked_files():
    try:
        out = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True, check=True).stdout
        return set(out.split("\n")) - {""}
    except (OSError, subprocess.CalledProcessError):
        found = set()
        for d, _dirs, files in os.walk(REPO):
            if "/.git" in d:
                continue
            found |= set(os.path.relpath(os.path.join(d, f), REPO) for f in files)
        return found


def git_ignored(rel):
    """Ignored in the kit checkout or, for a workspace path, by the workspace .gitignore."""
    try:
        return any(subprocess.run(["git", "check-ignore", "-q", "--no-index", r], cwd=REPO).returncode == 0
                   for r in (rel, TEMPLATE + "/" + rel))
    except OSError:
        return False


def instruction_docs():
    return sorted(os.path.relpath(p, REPO) for p in glob.glob(os.path.join(REPO, TEMPLATE, ".github", "**", "*.md"), recursive=True)
                  if ".zh-TW." not in p and "/skill-creator/" not in p)


def py_flags(path):
    return set(re.findall(r'"(--[a-z][a-z-]*)"', read(path)))


def deny_codes():
    codes = set()
    for p in glob.glob(os.path.join(HOOKS, "ctem_hooks", "*.py")):
        codes |= set(m for line in read(p).splitlines() if "Deny(" in line for m in re.findall(r',\s*\d,\s*"([a-z_]+)"\)', line))
    rules = json.loads(read(".ctem/hooks/risk_rules.json"))
    codes |= set(k for k, v in rules["commands"].items() if v.get("level") == 4)
    return codes


def telemetry_events():
    ev = set()
    for p in glob.glob(os.path.join(HOOKS, "**", "*.py"), recursive=True):
        ev |= set(re.findall(r'(?:telemetry\.log|_best_effort_log)\(\s*"([a-z_]+)"', read(p)))
    return ev


def guard_table(rel):
    text = read(rel)
    m = re.search(r"<!-- enforced-guards:start -->(.*?)<!-- enforced-guards:end -->", text, re.S)
    if not m:
        return None
    rows = []
    for line in m.group(1).strip().splitlines()[2:]:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        rows.append((cells[0], TICK.findall(cells[1]), TICK.findall(cells[-1])))
    return rows


class DocsMatchCode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tracked = tracked_files()
        cls.dirs = set()
        for f in cls.tracked:
            parts = f.split("/")
            cls.dirs |= set("/".join(parts[:i]) for i in range(1, len(parts)))

    def exists(self, rel):
        """A path of the kit checkout, or a workspace path that comes from workspace-template/."""
        rel = rel.rstrip("/")
        return any(r in self.tracked or r in self.dirs for r in (rel, TEMPLATE + "/" + rel))

    def test_referenced_paths_exist(self):
        bad = []
        for doc in USER_DOCS + instruction_docs():
            text = read(doc)
            for span in TICK.findall(text):
                tok = span.split()[0].rstrip(":,.;)").split("#")[0] if span.split() else ""
                if not tok.startswith(PATH_PREFIXES) or re.search(r"[<*{$]|\.\.\.", tok):
                    continue
                if tok not in EXTERNAL | GENERATED and not self.exists(tok) and not git_ignored(tok):
                    bad.append("%s: `%s`" % (doc, tok))
            for target in LINK.findall(TICK.sub("", FENCE.sub("", text))):
                if re.match(r"^[a-z]+:", target) or target.startswith("#"):
                    continue
                rel = os.path.normpath(os.path.join(os.path.dirname(doc), target.split("#")[0]))
                if not self.exists(rel):
                    bad.append("%s: link %s" % (doc, target))
        self.maxDiff = None
        self.assertEqual(bad, [], "docs name files that are not in the repository (or not a git-ignored runtime path)")

    def test_ledger_subcommands_and_flags_exist(self):
        src = read("scripts/ctem-ledger.py")
        subs = set(re.findall(r'add_parser\("([a-z-]+)"', src))
        flags = py_flags("scripts/ctem-ledger.py") | {"--help"}
        bad = []
        for doc in USER_DOCS + instruction_docs():
            for line in read(doc).splitlines():
                for m in re.finditer(r"ctem-ledger\.py\s+([a-z][a-z-]*)", line):
                    if m.group(1) not in subs and m.group(1) not in ("to", "is", "the", "and", "or", "writes"):
                        bad.append("%s: subcommand %s" % (doc, m.group(1)))
                if "ctem-ledger.py" in line:
                    for span in TICK.findall(line):
                        if "ctem-ledger.py" in span:
                            bad += ["%s: flag %s" % (doc, f) for f in re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", span) if f not in flags]
        self.assertEqual(bad, [])

    def test_other_script_flags_exist(self):
        known = {"ctem-scope-lock.py": py_flags("scripts/ctem-scope-lock.py") | {"--help"},
                 "ctem-init-workspace.py": py_flags("scripts/ctem-init-workspace.py") | {"--help"},
                 "ctem_hook.py": py_flags(".ctem/hooks/ctem_hook.py") | set(re.findall(r'"(--[a-z-]+)"', read(".ctem/hooks/ctem_hooks/selfcheck.py")))}
        bad = []
        for doc in USER_DOCS + instruction_docs():
            for span in TICK.findall(read(doc)):
                for script, flags in known.items():
                    if script in span:
                        bad += ["%s: %s %s" % (doc, script, f) for f in re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", span) if f not in flags]
        self.assertEqual(bad, [])

    def test_slash_commands_exist(self):
        names = set(os.path.basename(p)[:-len(".prompt.md")] for p in glob.glob(os.path.join(REPO, TEMPLATE, ".github", "prompts", "*.prompt.md")))
        names |= set(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(REPO, TEMPLATE, ".github", "skills", "*", "SKILL.md")))
        bad = []
        for doc in USER_DOCS + instruction_docs():
            for m in re.finditer(r"(?<![\w./-])/(ctem-[a-z0-9-]*[a-z0-9])", read(doc)):
                if m.group(1) not in names:
                    bad.append("%s: /%s" % (doc, m.group(1)))
        self.assertEqual(bad, [])

    def test_environment_variables_exist(self):
        code = ""
        for p in (glob.glob(os.path.join(REPO, "scripts", "*")) + glob.glob(os.path.join(HOOKS, "**", "*.py"), recursive=True)
                  + glob.glob(os.path.join(HOOKS, "*.sh"))):
            code += read(p)
        bad = []
        for doc in USER_DOCS + instruction_docs():
            for var in set(re.findall(r"\b(CTEM_[A-Z_]*[A-Z])\b", read(doc))):
                if var not in code:
                    bad.append("%s: %s" % (doc, var))
        self.assertEqual(bad, [])

    def test_enforced_guard_table_matches_the_code(self):
        known = deny_codes() | telemetry_events()
        required = deny_codes()
        tables = {}
        for doc in ("README.md", "README.zh-TW.md"):
            rows = guard_table(doc)
            self.assertTrue(rows, "%s has no enforced-guards table" % doc)
            listed = set()
            for guard, codes, where in rows:
                listed |= set(codes)
                self.assertTrue(set(codes) <= known, "%s row %r lists unknown codes %s" % (doc, guard, set(codes) - known))
                self.assertTrue(where and self.exists(where[0]), "%s row %r: implementation path %s" % (doc, guard, where[:1]))
                impl = read(where[0])
                for sym in where[1:]:
                    self.assertIn(sym, impl, "%s row %r: %s not found in %s" % (doc, guard, sym, where[0]))
            self.assertEqual(required - listed, set(), "%s does not list these enforced deny codes" % doc)
            tables[doc] = sorted(listed)
        self.assertEqual(tables["README.md"], tables["README.zh-TW.md"])

    def test_kit_checkout_is_not_a_workspace(self):
        self.assertFalse([f for f in self.tracked if f.startswith(".github/") and not f.startswith((".github/workflows/", ".github/skills/skill-creator/"))],
                         "user-facing workspace files belong in workspace-template/, not in the kit's .github/")
        self.assertFalse(os.path.exists(os.path.join(REPO, ".github", "hooks")))
        self.assertIn(TEMPLATE + "/.github/hooks/ctem.json", self.tracked)
        for g in GENERATED:
            self.assertIn('"%s"' % g, read("scripts/ctem-init-workspace.py"))
        for doc in ("README.md", "README.zh-TW.md", "docs/getting-started.md"):
            self.assertIn("ctem-init-workspace.py", read(doc), doc)

    def test_documented_gate_retry_default_matches_code(self):
        default = re.search(r'CTEM_GATE_RETRIES", "(\d+)"', read(".ctem/hooks/ctem_hooks/registration_gate.py")).group(1)
        for doc in USER_DOCS + instruction_docs():
            for m in re.finditer(r"CTEM_GATE_RETRIES`?\s*[(（](?:default|預設) (\d+)[)）]", read(doc)):
                self.assertEqual(m.group(1), default, doc)


if __name__ == "__main__":
    unittest.main()
