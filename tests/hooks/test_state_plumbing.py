"""Plumbing tests for state validation (postToolUse) and the registration gate (agentStop).

The ledger grammar checks are not implemented yet, so checks/blockers are injected through register().
Run: python3 tests/hooks/test_state_plumbing.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO, ".ctem", "hooks"))
HOOK = os.path.join(REPO, ".ctem", "hooks", "ctem_hook.py")

from ctem_hooks import registration_gate as gate  # noqa: E402
from ctem_hooks import state_validation as sv  # noqa: E402


class Plumbing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ctem-plumb-")
        self.run_dir = os.path.join(self.tmp, "run")
        os.makedirs(self.run_dir)
        self.state = os.path.join(self.tmp, "ctem-state.md")
        with open(self.state, "w") as f:
            f.write("| Current Phase | Validation |\n")
        os.environ.update(CTEM_RUN_DIR=self.run_dir, CTEM_STATE_FILE=self.state, CTEM_REPO_ROOT=REPO, CTEM_HOOKS="1")
        os.environ.pop("CTEM_GATE_RETRIES", None)
        self.saved = (list(sv.CHECKS), list(gate.BLOCKERS))
        sv.CHECKS[:] = []
        gate.BLOCKERS[:] = []

    def tearDown(self):
        sv.CHECKS[:], gate.BLOCKERS[:] = self.saved

    def events(self, name):
        path = os.path.join(self.run_dir, "telemetry.jsonl")
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return [e for e in (json.loads(l) for l in f if l.strip()) if e["event"] == name]

    def post(self, tool, args):
        env = dict(os.environ)
        p = subprocess.run([sys.executable, HOOK, "post"], capture_output=True, text=True, env=env, timeout=30,
                           input=json.dumps({"sessionId": "s", "toolCallId": "c", "toolName": tool, "toolArgs": args,
                                             "toolResult": {"resultType": "success"}, "cwd": REPO}))
        return p.returncode, (json.loads(p.stdout) if p.stdout.strip() else None)

    # postToolUse trigger and delivery
    def test_p01_untouched_state_is_not_validated(self):
        sv.register(lambda t, p: [("x", "boom")])
        self.assertIsNone(sv.validate_after_write({}, False))
        self.assertEqual(self.events("state_validation"), [])

    def test_p02_violations_become_additional_context(self):
        sv.register(lambda t, p: [("c1", "first"), ("c2", "second")])
        out = sv.validate_after_write({}, True)
        self.assertIn("[c1] first", out)
        self.assertIn("[c2] second", out)
        ev = self.events("state_validation")[0]
        self.assertEqual((ev["ok"], ev["count"]), (False, 2))

    def test_p03_long_violation_list_is_capped(self):
        sv.register(lambda t, p: [("c", "m%d" % i) for i in range(30)])
        out = sv.validate_after_write({}, True)
        self.assertIn("and 18 more", out)

    def test_p04_crashing_check_is_skipped_and_logged(self):
        def bad(t, p):
            raise RuntimeError("x")
        sv.register(bad)
        sv.register(lambda t, p: [("ok", "still reported")])
        self.assertIn("still reported", sv.validate_after_write({}, True))
        self.assertEqual(len(self.events("state_check_error")), 1)

    def test_p05_unreadable_state_reported(self):
        os.rename(self.state, self.state + ".gone")
        self.assertIn("cannot be read", sv.validate_after_write({}, True))

    def test_p06_entry_point_triggers_only_on_state_writes(self):
        rc, out = self.post("apply_patch", "*** Begin Patch\n*** Update File: ctem-state.md\n@@\n+x\n*** End Patch")
        self.assertEqual(rc, 0)
        self.assertEqual(len(self.events("state_validation")), 1)
        rc, out = self.post("apply_patch", "*** Begin Patch\n*** Update File: README.md\n@@\n+x\n*** End Patch")
        self.assertEqual(len(self.events("state_validation")), 1)
        rc, out = self.post("create", {"path": "/x/ctem-state.md", "file_text": "x"})
        self.assertEqual(len(self.events("state_validation")), 2)

    # agentStop retry limit
    def _stop(self, active):
        return gate.check_on_stop({"sessionId": "s", "stop_hook_active": active})

    def test_p07_no_blockers_lets_agent_stop(self):
        self.assertIsNone(self._stop(False))
        gate.register(lambda t, p: [])
        self.assertIsNone(self._stop(False))

    def test_p08_block_then_override_after_limit(self):
        gate.register(lambda t, p: [("unregistered", "H-001 needs an Exposure ID")])
        first = self._stop(False)
        self.assertEqual(first["decision"], "block")
        self.assertIn("H-001", first["reason"])
        self.assertEqual(self._stop(True)["decision"], "block")
        self.assertIsNone(self._stop(True))
        self.assertEqual(len(self.events("gate_override")), 1)
        self.assertEqual(len(self.events("gate_block")), 2)

    def test_p09_limit_is_configurable(self):
        os.environ["CTEM_GATE_RETRIES"] = "1"
        gate.register(lambda t, p: [("a", "b")])
        self.assertEqual(self._stop(False)["decision"], "block")
        self.assertIsNone(self._stop(True))

    def test_p10_progress_restarts_count(self):
        items = [[("a", "one")]]
        gate.register(lambda t, p: items[0])
        self._stop(False)
        self._stop(True)
        items[0] = [("a", "one"), ("b", "two")]
        self.assertEqual(self._stop(True)["decision"], "block")

    def test_p11_new_turn_restarts_count(self):
        gate.register(lambda t, p: [("a", "one")])
        self._stop(False)
        self._stop(True)
        self.assertEqual(self._stop(False)["decision"], "block")

    def test_p12_resolved_blockers_clear_counter(self):
        items = [[("a", "one")]]
        gate.register(lambda t, p: items[0])
        self._stop(False)
        items[0] = []
        self.assertIsNone(self._stop(True))
        items[0] = [("a", "one")]
        self._stop(False)
        self.assertEqual(self._stop(True)["decision"], "block")

    def test_p13_crashing_blocker_never_blocks(self):
        def bad(t, p):
            raise RuntimeError("x")
        gate.register(bad)
        self.assertIsNone(self._stop(False))
        self.assertEqual(len(self.events("gate_check_error")), 1)

    def test_p14_missing_state_does_not_block(self):
        gate.register(lambda t, p: [("a", "b")])
        os.rename(self.state, self.state + ".gone")
        self.assertIsNone(self._stop(False))


if __name__ == "__main__":
    unittest.main(verbosity=2)
