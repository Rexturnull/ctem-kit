"""Event handlers for the Copilot CLI hook events. Each returns (output dict or None, exit code)."""
import os
import re
import time

from . import grants, ledger_checks, policy, registration_gate, state_validation, telemetry
from .common import current_phase

EXIT_RE = re.compile(r"exited? with exit code (\d+)|completed with exit code (\d+)")


def _ids(p):
    return {"sessionId": p.get("sessionId") or p.get("session_id"), "toolCallId": p.get("toolCallId"),
            "agentId": p.get("agentId"), "toolName": p.get("toolName") or p.get("tool_name")}


def pre(p, t0):
    ids = _ids(p)
    telemetry.log("pre_start", turn=telemetry.current_turn(), **ids)
    d = policy.decide(p)
    if d.action == "ask" and d.pending:
        for cls, phase in d.pending:
            grants.add_pending(ids["toolCallId"], cls, phase)
    telemetry.log("pre_decision", decision=d.action, level=d.level, **{"class": d.cls}, reason=d.reason[:2000],
                  command=d.command, targets=d.targets, grantedBy=d.granted_by, phase=current_phase(),
                  turn=telemetry.current_turn(), latencyMs=int((time.time() - t0) * 1000), **ids)
    out = {"permissionDecision": d.action}
    if d.reason:
        out["permissionDecisionReason"] = d.reason
    return out, 0


def perm(p, t0):
    """Reached only when preToolUse did not decide (e.g. it timed out): fail closed."""
    ids = _ids(p)
    cmd = (p.get("toolInput") or {}).get("command") if isinstance(p.get("toolInput"), dict) else None
    telemetry.log("permission_fallthrough", command=cmd, note="preToolUse produced no decision; denying", **ids)
    return {"behavior": "deny", "message": "CTEM guard: this call was not approved by the preToolUse policy (hook timeout or error). Retry with a simpler command."}, 0


def post(p, t0):
    ids = _ids(p)
    res = p.get("toolResult") or {}
    text = res.get("textResultForLlm") or ""
    m = EXIT_RE.search(text[-200:])
    code = int(m.group(1) or m.group(2)) if m else None
    telemetry.log("post", resultType=res.get("resultType"), exitCode=code, turn=telemetry.current_turn(), **ids)
    gk = grants.confirm(ids["toolCallId"], ids["sessionId"]) if ids["toolCallId"] else None
    if gk:
        telemetry.log("grant_recorded", grantKey=gk, **ids)
    touched = bool(policy.touches_state_file(p))
    feedback = state_validation.validate_after_write(p, touched) if touched else None
    ledger_feedback = ledger_checks.validate_if_changed()
    feedback = "\n\n".join(x for x in (feedback, ledger_feedback) if x) or None
    return ({"additionalContext": feedback} if feedback else None), 0


def postfail(p, t0):
    telemetry.log("post_failure", error=str(p.get("error"))[:500], **_ids(p))
    return None, 0


def prompt(p, t0):
    ids = _ids(p)
    r = telemetry.next_turn(bool(p.get("agentId")))
    telemetry.log("prompt", counted=r["counted"], why=r["why"], turn=r["turn"], promptChars=len(p.get("prompt") or ""), **ids)
    return None, 0


def stop(p, t0):
    ids = _ids(p)
    verdict = registration_gate.check_on_stop(p)
    if verdict and verdict.get("decision") == "block":
        telemetry.update_state("counters", lambda st: st.__setitem__("continuation_pending", True))
        telemetry.log("stop_blocked", reason=str(verdict.get("reason"))[:500], stopHookActive=p.get("stop_hook_active"), **ids)
        return verdict, 0
    telemetry.log("stop", stopHookActive=p.get("stop_hook_active"), **ids)
    return None, 0


def lifecycle(name):
    def h(p, t0):
        extra = {}
        if name == "session_start":
            extra = {"model": os.environ.get("CTEM_MODEL"), "reasoningEffort": os.environ.get("CTEM_EFFORT")}
        telemetry.log(name, reason=p.get("reason"), source=p.get("source"), agentName=p.get("agentName"), **dict(_ids(p), **extra))
        return None, 0
    return h


HANDLERS = {
    "pre": pre, "perm": perm, "post": post, "postfail": postfail, "prompt": prompt, "stop": stop,
    "start": lifecycle("session_start"), "end": lifecycle("session_end"),
    "substart": lifecycle("subagent_start"), "substop": lifecycle("subagent_stop"), "notify": lifecycle("notification"),
}
FAIL_CLOSED = ("pre", "perm")
