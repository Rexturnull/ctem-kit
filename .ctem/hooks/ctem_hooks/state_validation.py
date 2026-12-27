"""State-file validation after writes to ctem-state.md (postToolUse additionalContext).

This module is the plumbing only: it reads the state file after a write, runs the registered checks, logs the
result and returns the feedback text for the agent. The ledger grammar checks are NOT implemented yet: they wait for
the final ledger format (round 3) and plug in through register().

TODO(ledger-grammar): add a checks module (parse the fixed ledger table, enforce the machine-checkable invariants)
and call register(<check>) from it. A check is fn(state_text, payload) -> list of (code, message).
"""
from . import telemetry
from .common import state_file_path

MAX_LISTED = 12
CHECKS = []


def register(check):
    CHECKS.append(check)
    return check


def run_checks(text, payload):
    """Run every registered check; a crashing check is logged and skipped, never fatal."""
    found = []
    for check in CHECKS:
        try:
            found.extend(check(text, payload) or [])
        except Exception as e:  # noqa: BLE001
            telemetry.log("state_check_error", check=getattr(check, "__name__", "?"), error="%s: %s" % (type(e).__name__, e))
    return found


def format_feedback(violations):
    lines = ["CTEM state validation: ctem-state.md has %d problem(s). Fix them now with a follow-up edit (do not delete "
             "existing rows):" % len(violations)]
    for code, msg in violations[:MAX_LISTED]:
        lines.append("- [%s] %s" % (code, msg))
    if len(violations) > MAX_LISTED:
        lines.append("- ... and %d more" % (len(violations) - MAX_LISTED))
    return "\n".join(lines)


def validate_after_write(payload, touched_state_file):
    """Return additionalContext text for the agent, or None when the state file is valid or was not touched."""
    if not touched_state_file:
        return None
    try:
        text = state_file_path().read_text(encoding="utf-8")
    except OSError as e:
        telemetry.log("state_validation", ok=False, violations=[["unreadable", str(e)]])
        return "CTEM state validation: ctem-state.md cannot be read after your write (%s). Check that the file exists." % e
    found = run_checks(text, payload)
    telemetry.log("state_validation", ok=not found, count=len(found), codes=sorted(set(c for c, _ in found)),
                  checks=len(CHECKS))
    return format_feedback(found) if found else None
