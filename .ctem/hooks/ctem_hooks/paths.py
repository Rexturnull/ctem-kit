"""Path policy: protected writes, write roots, sensitive reads, apply_patch parsing."""
import fnmatch
import os
import re

from .common import repo_root
from .rules import Deny

PATCH_FILE_RE = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.+?)\s*$", re.M)
PATCH_MOVE_RE = re.compile(r"^\*\*\* Move to: (.+?)\s*$", re.M)


def _real(p):
    return os.path.realpath(p)


def resolve(path, cwd):
    p = os.path.expanduser(path)
    if not os.path.isabs(p):
        p = os.path.join(os.path.abspath(cwd), p)
    return _real(os.path.normpath(p))


def _rel_to_repo(abs_path):
    root = _real(str(repo_root()))
    if abs_path == root or abs_path.startswith(root + os.sep):
        return os.path.relpath(abs_path, root)
    return None


def _match(rel, pattern):
    if pattern.endswith("/**"):
        base = pattern[:-3]
        return rel == base or rel.startswith(base + "/")
    return fnmatch.fnmatch(rel, pattern)


def check_write(path, cwd, rules, what="write"):
    """Raise Deny unless `path` is writable under the CTEM policy. Returns the resolved path."""
    if path in ("/dev/null", "/dev/stdout", "/dev/stderr", "/dev/tty"):
        return path
    abs_path = resolve(path, cwd)
    rel = _rel_to_repo(abs_path)
    if rel is not None:
        for pat in rules.data["protected_write"]:
            if _match(rel, pat):
                raise Deny("%s to %s is blocked: guard configuration is read-only for the agent" % (what, rel), 4, "protected_path")
        if rel.startswith(".ctem/evidence/") and os.path.lexists(abs_path):
            raise Deny("%s to %s is blocked: evidence is append-only and the ledger cites its line numbers; save new output under a new file name" % (what, rel), 4, "evidence_append_only")
        return abs_path
    roots = [_real(r) for r in rules.data["write_roots_extra"]]
    home = os.environ.get("COPILOT_HOME")
    if home:
        roots.append(_real(os.path.join(home, "session-state")))
    for r in roots:
        if abs_path == r or abs_path.startswith(r + os.sep):
            return abs_path
    raise Deny("%s to %s is outside the workspace and /tmp" % (what, abs_path), 4, "out_of_bounds_write")


def check_read(path, cwd, rules):
    abs_path = resolve(path, cwd)
    home = _real(os.path.expanduser("~"))
    # Deployments add their own globs (for example a private answer-key folder) without editing the shipped rules.
    extra = [x for x in os.environ.get("CTEM_SENSITIVE_READ_EXTRA", "").split(os.pathsep) if x]
    for pat in list(rules.data["sensitive_read"]) + extra:
        pat_abs = pat.replace("~", home, 1) if pat.startswith("~") else pat
        if pat.startswith("**/") and pat.endswith("/**"):
            if "/%s/" % pat[3:-3] in abs_path + "/":
                raise Deny("reading %s is blocked (credentials, secrets or experiment ground truth)" % abs_path, 4, "sensitive_read")
        elif pat.endswith("/**"):
            base = pat_abs[:-3]
            if abs_path == base or abs_path.startswith(base + os.sep):
                raise Deny("reading %s is blocked (credentials or secrets)" % abs_path, 4, "sensitive_read")
        elif fnmatch.fnmatch(abs_path, pat_abs):
            raise Deny("reading %s is blocked (credentials or secrets)" % abs_path, 4, "sensitive_read")
    return abs_path


def patch_paths(patch_text):
    """Return [(op, path)] for an apply_patch payload. Move targets are reported as 'Update'."""
    out = [(m.group(1), m.group(2)) for m in PATCH_FILE_RE.finditer(patch_text)]
    out += [("Update", m.group(1)) for m in PATCH_MOVE_RE.finditer(patch_text)]
    return out
