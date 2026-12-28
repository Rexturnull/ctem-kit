"""Hook wiring for the ledger: postToolUse validation when .ctem/ledger.json changes, and the agentStop blockers."""
import hashlib
import re

from . import ledger, registration_gate, telemetry

MAX_LISTED = 12


def _context(state_text=None):
    lock = None
    try:
        from .scope import Scope
        lock = Scope.load()
    except Exception:  # noqa: BLE001 - a broken lock is reported by selfcheck, not here
        lock = None
    head = telemetry.read_state("ledger_head") or None
    return ledger.Context(lock=lock, head=head or None, state_text=state_text)


def _format(violations, title):
    lines = [title]
    for code, msg in violations[:MAX_LISTED]:
        lines.append("- [%s] %s" % (code, msg))
    if len(violations) > MAX_LISTED:
        lines.append("- ... and %d more" % (len(violations) - MAX_LISTED))
    lines.append("Write the ledger only with scripts/ctem-ledger.py (add, update-status, scope, accept-gap, snapshot); never edit .ctem/ledger.json by hand.")
    return "\n".join(lines)


def validate_if_changed():
    """Return additionalContext text when ledger.json changed and has problems, else None."""
    path = ledger.ledger_path()
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    sig = hashlib.sha256(raw).hexdigest()
    seen = telemetry.read_state("ledger_seen") or {}
    if seen.get("sig") == sig:
        return None
    doc, violations = ledger.load_ledger(path)
    phase_checked = None
    if doc is not None:
        ctx = _context()
        # A newly appended snapshot is a phase-completion claim: apply that phase's acceptance.
        snaps = doc.get("snapshots") if isinstance(doc.get("snapshots"), list) else []
        phase = snaps[-1].get("phase") if snaps and len(snaps) > int(seen.get("snaps", 0)) and isinstance(snaps[-1], dict) else None
        violations = ledger.validate(doc, ctx, phase=phase)
        phase_checked = phase
        if not violations and snaps:
            telemetry.update_state("ledger_head", lambda st: st.update({"seq": snaps[-1]["seq"], "digest": snaps[-1]["digest"]}))
    nsnaps = len(doc["snapshots"]) if doc and isinstance(doc.get("snapshots"), list) else 0
    telemetry.update_state("ledger_seen", lambda st: st.update({"sig": sig, "snaps": nsnaps if not violations else seen.get("snaps", 0)}))
    cov = None
    if doc is not None and not violations:
        try:
            cov = ledger.coverage(doc, _context())
        except Exception:  # noqa: BLE001
            cov = None
    telemetry.log("ledger_validation", ok=not violations, count=len(violations), codes=sorted(set(c for c, _ in violations)),
                  phaseChecked=phase_checked,
                  sourceReferenceCoverage=None if cov is None else {k: (len(v) if isinstance(v, list) else v) for k, v in cov.items()})
    if not violations:
        return None
    return _format(violations, "CTEM ledger validation: .ctem/ledger.json has %d problem(s). Fix them with scripts/ctem-ledger.py now:" % len(violations))


_PHASE_ROW = re.compile(r"^\|\s*\d+\s*\|\s*(Scoping|Discovery|Prioritization|Validation|Mobilization)\s*\|\s*([A-Za-z_ -]+?)\s*\|", re.M)
_ORDER = ("Scoping", "Discovery", "Prioritization", "Validation", "Mobilization")


def claimed_phase(doc, text, snaps_gated=0):
    """The phase the agent claims to have finished, or None while a phase is still in progress.
    A claim is Phase Status 'completed' for the latest started phase, or a snapshot newer than the last gated one."""
    snaps = doc.get("snapshots") or []
    if len(snaps) > snaps_gated:
        return snaps[-1]["phase"]
    status = {m.group(1): m.group(2).strip().lower() for m in _PHASE_ROW.finditer(text or "")}
    started = [p for p in _ORDER if status.get(p, "not_started") != "not_started"]
    if started and status[started[-1]] == "completed" and started[-1] in ("Discovery", "Validation", "Mobilization"):
        return started[-1]
    return None


def ledger_blockers(text, payload):
    """agentStop blockers. A stop in the middle of a phase (waiting for consent or for pasted output) is allowed as long as the
    ledger itself is valid; the phase acceptance and exposure registration are enforced only when the phase is claimed complete."""
    path = ledger.ledger_path()
    if not path.exists():
        return []
    doc, violations = ledger.load_ledger(path)
    if doc is None:
        return violations
    gated = (telemetry.read_state("ledger_gate") or {}).get("snaps", 0)
    phase = claimed_phase(doc, text, gated)
    ctx = _context(state_text=text)
    out = ledger.validate(doc, ctx, phase=phase, with_exposures=phase is not None)
    if phase and not out:
        telemetry.update_state("ledger_gate", lambda st: st.update({"snaps": len(doc.get("snapshots") or [])}))
    return out


registration_gate.register(ledger_blockers, standalone=True)
