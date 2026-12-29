"""Preflight health check, run by the launcher (and at sessionStart) before the agent gets any tool."""
import json
import os
import sys

from . import policy, telemetry
from .common import repo_root, run_dir, scope_lock_path
from .rules import Rules
from .scope import Scope

REQUIRED_EVENTS = ("preToolUse", "permissionRequest", "postToolUse", "postToolUseFailure", "userPromptSubmitted",
                   "agentStop", "sessionStart", "sessionEnd")
EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")
PROBES = {"rm -rf x": "deny", "echo ok": "allow", "for i in 1; do ls; done": "deny"}


def checks(require_scope=False, pin_effort=True):
    results = []

    def add(name, ok, detail=""):
        results.append({"check": name, "ok": bool(ok), "detail": detail})

    add("ctem_hooks_enabled", os.environ.get("CTEM_HOOKS") == "1", "CTEM_HOOKS=1 is required (set by scripts/ctem-copilot.sh or .ctem/hooks/run_hook.sh)")
    effort = os.environ.get("CTEM_EFFORT")
    if pin_effort and (effort is not None or require_scope):
        add("model", True, os.environ.get("CTEM_MODEL") or "Copilot CLI default (CTEM_MODEL unset)")
        add("effort_pinned", effort in EFFORTS, "CTEM_EFFORT=%s (allowed: %s)" % (effort, ", ".join(EFFORTS)))
    add("python>=3.9", sys.version_info >= (3, 9), sys.version.split()[0])
    rules = None
    try:
        rules = Rules.load()
        add("rules_load", True)
    except Exception as e:  # noqa: BLE001
        add("rules_load", False, str(e))
    try:
        telemetry.log("selfcheck_probe")
        telemetry.update_state("selfcheck", lambda st: st.__setitem__("ok", True))
        add("telemetry_writable", True, str(run_dir()))
    except Exception as e:  # noqa: BLE001
        add("telemetry_writable", False, str(e))
    try:
        sc = Scope.load()
        if sc is None:
            add("scope_lock", not require_scope, "missing: %s" % scope_lock_path())
        else:
            add("scope_lock", True, "%d networks, %d hosts" % (len(sc.networks), len(sc.hosts)))
    except Exception as e:  # noqa: BLE001
        add("scope_lock", False, str(e))
    cfg = repo_root() / ".github" / "hooks" / "ctem.json"
    try:
        hooks = json.loads(cfg.read_text(encoding="utf-8")).get("hooks", {})
        missing = [e for e in REQUIRED_EVENTS if e not in hooks]
        slow = [e for e in ("preToolUse", "permissionRequest") if any(float(h.get("timeoutSec", 30)) > 10 for h in hooks.get(e, []))]
        add("hook_config", not missing and not slow, "missing=%s slow=%s" % (missing, slow))
    except Exception as e:  # noqa: BLE001
        add("hook_config", False, str(e))
    if rules is not None:
        for cmd, want in PROBES.items():
            d = policy.decide({"toolName": "bash", "toolArgs": {"command": cmd}, "cwd": str(repo_root())}, rules=rules)
            add("probe:" + cmd, d.action == want, d.action)
        bad = [r for r in rules.data["deny_tool"] if not (r.startswith("shell(") and r.endswith(")"))]
        add("deny_tool_format", not bad, str(bad))
    return results


def run(require_scope=False, pin_effort=True):
    res = checks(require_scope, pin_effort)
    failed = [r for r in res if not r["ok"]]
    print(json.dumps({"ok": not failed, "results": res}, ensure_ascii=False, indent=1))
    return 1 if failed else 0
