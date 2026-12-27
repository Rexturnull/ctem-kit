"""Per-phase batch consent for L2 commands. Grants are recorded only after the CLI confirms approval."""
import json
import os

from .common import now_iso
from .telemetry import read_state, update_state


def key(cls, phase):
    return "%s|%s" % (cls, phase)


def active(cls, phase):
    """Return the granting toolCallId or None."""
    g = read_state("grants").get("granted", {}).get(key(cls, phase))
    return g.get("toolCallId") if g else None


def add_pending(tool_call_id, cls, phase):
    def fn(st):
        st.setdefault("pending", {})[tool_call_id] = {"class": cls, "phase": phase, "ts": now_iso()}
    update_state("grants", fn)


def consent_result(session_id, tool_call_id):
    """Look up the CLI's own permission.completed record. Returns the result kind or None."""
    home = os.environ.get("COPILOT_HOME") or os.path.expanduser("~/.copilot")
    path = os.path.join(home, "session-state", session_id or "", "events.jsonl")
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()[-400:]
    except OSError:
        return None
    for line in reversed(lines):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        d = e.get("data") or {}
        if e.get("type") == "permission.completed" and d.get("toolCallId") == tool_call_id:
            return (d.get("result") or {}).get("kind")
    return None


def confirm(tool_call_id, session_id):
    """Promote a pending grant to granted when the CLI recorded an approval. Returns the grant key or None."""
    def fn(st):
        p = st.get("pending", {}).get(tool_call_id)
        return dict(p) if p else None
    pending = update_state("grants", fn)
    if not pending:
        return None
    if consent_result(session_id, tool_call_id) != "approved":
        return None
    k = key(pending["class"], pending["phase"])

    def fn2(st):
        st.setdefault("granted", {})[k] = {"toolCallId": tool_call_id, "ts": now_iso()}
        st.get("pending", {}).pop(tool_call_id, None)
    update_state("grants", fn2)
    return k
