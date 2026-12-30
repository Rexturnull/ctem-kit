"""Shared paths and small helpers for the CTEM Copilot CLI hooks (stdlib only, Python 3.9+)."""
import json
import os
import re
import time
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parent.parent
CTEM_DIR = HOOKS_DIR.parent


def repo_root():
    env = os.environ.get("CTEM_REPO_ROOT")
    return Path(env).resolve() if env else CTEM_DIR.parent


def run_dir():
    """Per-run directory for telemetry, grants and counters (created by the launcher)."""
    env = os.environ.get("CTEM_RUN_DIR")
    d = Path(env) if env else repo_root() / ".ctem" / "telemetry" / "default"
    d.mkdir(parents=True, exist_ok=True)
    return d


def scope_lock_path():
    env = os.environ.get("CTEM_SCOPE_LOCK")
    return Path(env) if env else repo_root() / ".ctem" / "scope.lock.json"


def rules_path():
    # Always the rules file next to the hook code: no environment variable may swap in other rules.
    return HOOKS_DIR / "risk_rules.json"


def state_file_path():
    env = os.environ.get("CTEM_STATE_FILE")
    return Path(env) if env else repo_root() / "ctem-state.md"


def now_iso():
    t = time.time()
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + ".%03dZ" % int((t % 1) * 1000)


def load_json(path):
    with open(str(path), "r", encoding="utf-8") as f:
        return json.load(f)


_SESSION_ROW = re.compile(r"^\|\s*Session ID\s*\|\s*(.*?)\s*\|\s*$", re.M)


def state_session_id(text):
    """Session ID written in ctem-state.md, or None while it is unset or still the template placeholder."""
    m = _SESSION_ROW.search(text or "")
    if not m or not m.group(1) or m.group(1).startswith("*("):
        return None
    return m.group(1)


def assessment_session_id():
    """The assessment Session ID from ctem-state.md (None when unset or unreadable); telemetry records are stamped with it."""
    try:
        return state_session_id(state_file_path().read_text(encoding="utf-8"))
    except OSError:
        return None


_PHASE_RE = re.compile(r"^\|\s*Current Phase\s*\|\s*(.*?)\s*\|\s*$", re.M)
_KNOWN_PHASES = ("Scoping", "Discovery", "Prioritization", "Validation", "Mobilization")


def current_phase():
    """Phase name from ctem-state.md, or 'unknown' when unset or unreadable."""
    try:
        text = state_file_path().read_text(encoding="utf-8")
    except OSError:
        return "unknown"
    m = _PHASE_RE.search(text)
    if not m:
        return "unknown"
    value = m.group(1)
    for p in _KNOWN_PHASES:
        if p.lower() in value.lower():
            return p
    return "unknown"
