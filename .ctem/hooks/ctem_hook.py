#!/usr/bin/env python3
"""Entry point for CTEM Copilot CLI hooks.

Usage: ctem_hook.py <pre|perm|post|postfail|prompt|stop|start|end|substart|substop|notify>
       ctem_hook.py --selfcheck [--require-scope | --vscode]

Runs in a CTEM workspace (created by scripts/ctem-init-workspace.py) under Copilot CLI and VS Code's Copilot harness, through
.github/hooks/ctem.json and run_hook.sh; both send the
same camelCase payloads. Without a launcher-provided CTEM_RUN_DIR, state is kept per session id so grants never leak
from one chat session into another.

Safety properties: an internal watchdog fires before the CLI's own timeout (which fails open),
errors on the decision path exit 2 (the CLI treats that as deny), and every outcome is logged.
"""
import json
import os
import signal
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

BUDGET = float(os.environ.get("CTEM_HOOK_BUDGET", "3.0"))


def _best_effort_log(event, **kw):
    try:
        from ctem_hooks import telemetry
        telemetry.log(event, **kw)
    except Exception:
        pass


def _watchdog(signum, frame):
    _best_effort_log("hook_timeout", budgetSec=BUDGET, hookEvent=sys.argv[1] if len(sys.argv) > 1 else None)
    sys.stderr.write("CTEM guard: hook exceeded its %.1fs budget; denying\n" % BUDGET)
    os._exit(2)


def _session_header():
    """Called by the launcher: record the pinned model, effort and platform at the top of the telemetry."""
    import platform
    from ctem_hooks import telemetry
    telemetry.log("session_header", model=os.environ.get("CTEM_MODEL"), reasoningEffort=os.environ.get("CTEM_EFFORT"),
                  copilotVersion=os.environ.get("CTEM_COPILOT_VERSION"), python=platform.python_version(),
                  platform=platform.system() + "-" + platform.machine(), runId=os.path.basename(os.environ.get("CTEM_RUN_DIR", "")))
    return 0


def _session_run_dir(payload):
    """VS Code has no launcher to create a run dir: derive one from the session id (sanitised) instead of a shared default."""
    if os.environ.get("CTEM_RUN_DIR"):
        return
    sid = str(payload.get("sessionId") or payload.get("session_id") or "")
    sid = "".join(c for c in sid if c.isalnum() or c in "-_")[:64]
    if sid:
        from ctem_hooks.common import repo_root
        os.environ["CTEM_RUN_DIR"] = str(repo_root() / ".ctem" / "telemetry" / ("session-" + sid))


def main(argv):
    if len(argv) > 1 and argv[1] == "--selfcheck":
        from ctem_hooks import selfcheck
        return selfcheck.run(require_scope="--require-scope" in argv or "--vscode" in argv, pin_effort="--vscode" not in argv)
    if len(argv) > 1 and argv[1] == "--header":
        return _session_header()
    # Every call is reviewed: the hooks run only where a workspace's .github/hooks/ctem.json registers them, and nothing
    # in the environment can switch them off.
    event = argv[1] if len(argv) > 1 else ""
    from ctem_hooks import handlers
    fn = handlers.HANDLERS.get(event)
    if fn is None:
        sys.stderr.write("CTEM guard: unknown hook event %r\n" % event)
        return 2
    signal.signal(signal.SIGALRM, _watchdog)
    signal.setitimer(signal.ITIMER_REAL, BUDGET)
    t0 = time.time()
    fail_code = 2 if event in handlers.FAIL_CLOSED else 1
    try:
        raw = sys.stdin.read()
        if not raw.strip() and event in handlers.FAIL_CLOSED:
            raise ValueError("empty payload")
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            raise ValueError("payload is not an object")
        _session_run_dir(payload)
        if event in handlers.FAIL_CLOSED and "tool_name" in payload and "toolName" not in payload:
            # snake_case payloads on a camelCase config come from VS Code's deprecated Local harness, which ignores our
            # JSON verdict; exit 2 is the only signal it honours, so block instead of silently allowing.
            _best_effort_log("unsupported_harness", hookEvent=event, toolName=payload.get("tool_name"))
            sys.stderr.write("CTEM guard: this session uses the Local harness, which the CTEM hooks do not support. "
                             "Set Session Target to Copilot in the chat input and use the Agent or ctem-flow agent.\n")
            return 2
        out, code = fn(payload, t0)
    except Exception as e:  # noqa: BLE001 - every failure must map to an exit code
        _best_effort_log("hook_error", hookEvent=event, error="%s: %s" % (type(e).__name__, e))
        sys.stderr.write("CTEM guard error (%s): %s: %s\n" % (event, type(e).__name__, e))
        return fail_code
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    if out:
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
