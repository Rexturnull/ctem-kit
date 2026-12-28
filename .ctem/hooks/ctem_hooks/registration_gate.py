"""Registration gate (agentStop): keep the agent working while required ledger/exposure bookkeeping is open.

This module is the plumbing only: blocker lookup is pluggable and the retry limit is implemented. The actual blocker
rules (unresolved ledger rows, verified rows without an Exposure ID) wait for the final ledger grammar (round 3).

TODO(ledger-grammar): register(<blocker>) from the ledger checks module. A blocker is fn(state_text, payload) ->
list of (code, message).

Retry limit: the first stop with open blockers is always blocked. The CLI then continues the agent and the next
agentStop has stop_hook_active=true; the gate blocks again until CTEM_GATE_RETRIES blocks (default 2) for the same
set of blockers were issued, then lets the agent stop and logs `gate_override` (the CLI itself caps blocks at 8).
A changed set of blockers means progress and restarts the count; a stop with stop_hook_active=false (new user
turn) also restarts it.
"""
import hashlib
import os

from . import telemetry
from .common import state_file_path

BLOCKERS = []


def register(blocker, standalone=False):
    """standalone=True: the blocker reads its own files and also runs when ctem-state.md is missing."""
    blocker.standalone = standalone
    BLOCKERS.append(blocker)
    return blocker


def max_blocks():
    try:
        return max(1, int(os.environ.get("CTEM_GATE_RETRIES", "2")))
    except ValueError:
        return 2


def find_blockers(text, payload):
    found = []
    for b in BLOCKERS:
        if text is None and not getattr(b, "standalone", False):
            continue
        try:
            found.extend(b(text, payload) or [])
        except Exception as e:  # noqa: BLE001
            telemetry.log("gate_check_error", check=getattr(b, "__name__", "?"), error="%s: %s" % (type(e).__name__, e))
    return found


def _reason(blockers):
    lines = ["CTEM registration gate: you cannot finish yet. Resolve these items first (ledger problems with scripts/ctem-ledger.py; exposure entries in reports/assets/<asset>.md and ctem-state.md):"]
    lines += ["- [%s] %s" % (c, m) for c, m in blockers[:12]]
    return "\n".join(lines)


def check_on_stop(payload):
    """Return {"decision": "block", "reason": ...} or None to let the agent stop."""
    if not BLOCKERS:
        return None
    try:
        text = state_file_path().read_text(encoding="utf-8")
    except OSError:
        text = None  # blockers that do not need ctem-state.md (marked standalone) still run
    blockers = find_blockers(text, payload)
    active = bool(payload.get("stop_hook_active") or payload.get("stopHookActive"))
    if not blockers:
        telemetry.update_state("gate", lambda st: st.clear())
        return None
    fp = hashlib.sha1("|".join(sorted("%s:%s" % b for b in blockers)).encode("utf-8")).hexdigest()[:12]
    limit = max_blocks()

    def step(st):
        if st.get("fingerprint") != fp or not active:
            st["fingerprint"], st["blocks"] = fp, 0
        if st["blocks"] >= limit:
            return None
        st["blocks"] += 1
        return st["blocks"]

    n = telemetry.update_state("gate", step)
    codes = sorted(set(c for c, _ in blockers))
    if n is None:
        telemetry.log("gate_override", fingerprint=fp, limit=limit, codes=codes)
        return None
    telemetry.log("gate_block", fingerprint=fp, attempt=n, limit=limit, stopHookActive=active, codes=codes)
    return {"decision": "block", "reason": _reason(blockers)}
