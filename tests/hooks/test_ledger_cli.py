"""Integration tests that drive scripts/ctem-ledger.py as a subprocess in a throwaway repo root.
Run: python3 tests/hooks/test_ledger_cli.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CLI = os.path.join(REPO, "scripts", "ctem-ledger.py")
sys.path.insert(0, os.path.join(REPO, ".ctem", "hooks"))
KEY = "10.0.0.5:22/tcp"
REF = ".ctem/evidence/scan1.txt#L2-2"


class CliCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="ctem-cli-")
        os.makedirs(os.path.join(self.root, ".ctem", "evidence"))
        os.makedirs(os.path.join(self.root, "reports", "sessions"))
        with open(os.path.join(self.root, ".ctem", "evidence", "scan1.txt"), "w") as f:
            f.write("PORT STATE\n22/tcp open ssh OpenSSH 8.9p1\n80/tcp closed http\n")
        self.env = dict(os.environ, CTEM_REPO_ROOT=self.root, CTEM_RUN_DIR=os.path.join(self.root, "run"),
                        CTEM_SCOPE_LOCK=os.path.join(self.root, "none.json"))
        os.makedirs(self.env["CTEM_RUN_DIR"])
        self.ledger = os.path.join(self.root, ".ctem", "ledger.json")
        self.state = os.path.join(self.root, "ctem-state.md")

    def cli(self, *args, ok=True):
        p = subprocess.run([sys.executable, CLI] + list(args), env=self.env, capture_output=True, text=True)
        if ok:
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        else:
            self.assertNotEqual(p.returncode, 0, p.stdout)
        return p

    def doc(self):
        with open(self.ledger) as f:
            return json.load(f)

    def start(self, session="S-1"):
        self.cli("init", "--session", session, "--host", "10.0.0.5")
        self.cli("scope", "--key", KEY, "--state", "open", "--probe-ref", REF)
        self.cli("add", "--service-key", KEY, "--observation", "Banner OpenSSH_8.9p1 on connect",
                 "--hypothesis", "Password guessing may succeed", "--source-ref", REF)


class Supersede(CliCase):
    def test_supersede_links_both_rows_in_one_save(self):
        self.start()
        out = self.cli("supersede", "--id", "H-001", "--reason", "Re-probed after the banner changed",
                       "--observation", "Banner now reports OpenSSH_9.0p1", "--hypothesis", "Newer build may still allow guessing",
                       "--source-ref", REF)
        self.assertEqual(out.stdout.strip(), "H-002")
        rows = {r["id"]: r for r in self.doc()["rows"]}
        self.assertEqual(rows["H-001"]["status"], "superseded")
        self.assertEqual(rows["H-001"]["supersededBy"], ["H-002"])
        self.assertEqual(rows["H-002"]["carriedFrom"], "H-001")
        self.cli("check")

    def test_supersede_twice_is_refused(self):
        self.start()
        args = ["supersede", "--id", "H-001", "--reason", "Re-probed", "--observation", "Banner now reports OpenSSH_9.0p1",
                "--hypothesis", "Newer build may allow guessing", "--source-ref", REF]
        self.cli(*args)
        self.cli(*args, ok=False)


class Archive(CliCase):
    def write_state(self, sid):
        with open(self.state, "w") as f:
            f.write("| Field | Value |\n|---|---|\n| Session ID | %s |\n| Current Phase | Discovery |\n" % sid)

    def test_archive_copies_and_init_archive_starts_fresh(self):
        self.start("S-1")
        self.cli("archive")
        arch = os.path.join(self.root, "reports", "sessions", "S-1.ledger.json")
        with open(arch) as f:
            self.assertEqual(json.load(f), self.doc())
        self.cli("archive", ok=False)
        self.cli("init", "--session", "S-2", "--host", "10.0.0.5", ok=False)
        self.cli("init", "--archive", "--session", "S-2", "--host", "10.0.0.5")
        d = self.doc()
        self.assertEqual((d["sessionId"], d["rows"], d["snapshots"]), ("S-2", [], []))
        self.assertTrue(os.path.exists(arch))

    def test_session_id_must_match_ctem_state(self):
        self.write_state("S-2")
        self.cli("init", "--session", "S-1", "--host", "10.0.0.5", ok=False)
        self.cli("init", "--session", "S-2", "--host", "10.0.0.5")
        self.write_state("S-3")
        p = self.cli("check", ok=False)
        self.assertIn("session_mismatch", p.stdout)

    def test_init_without_archive_names_the_exact_command(self):
        self.start("S-1")
        p = self.cli("init", "--session", "S-2", "--host", "10.0.0.5", ok=False)
        self.assertIn("init --session S-2 --host 10.0.0.5 --archive", p.stderr)

    def test_failed_init_archive_keeps_the_old_ledger(self):
        self.start("S-1")
        self.write_state("S-9")
        self.cli("init", "--session", "S-2", "--host", "10.0.0.5", "--archive", ok=False)
        self.assertEqual(self.doc()["sessionId"], "S-1")

    def test_unset_state_session_is_ignored(self):
        self.write_state("*(initialized by coordinator)*")
        self.cli("init", "--session", "S-1", "--host", "10.0.0.5")
        self.cli("check")


class Consent(CliCase):
    T0 = 1700000000000

    def log(self, **rec):
        with open(os.path.join(self.env["CTEM_RUN_DIR"], "telemetry.jsonl"), "a") as f:
            f.write(json.dumps(rec) + "\n")

    def ask(self, tid, command, level, at=0):
        self.log(event="pre_decision", toolCallId=tid, decision="ask", level=level, command=command, epochMs=self.T0 + at)

    def test_accept_gap_walks_pre_cli_post(self):
        self.start()
        gap = "10.0.0.5:8081/tcp"
        self.cli("scope", "--key", gap)
        self.ask("tc-gap-1", "python3 scripts/ctem-ledger.py accept-gap --service-key %s --reason window closed" % gap, 3)
        self.cli("accept-gap", "--service-key", gap, "--reason", "Engagement window closed before the scan")
        self.assertEqual(self.doc()["rows"][-1]["consentRef"], {"kind": "accepted-gap", "id": "tc-gap-1"})
        self.assertIn("consent_ref", self.cli("check", ok=False).stdout)
        self.log(event="post", toolCallId="tc-gap-1", exitCode=0, epochMs=self.T0 + 1000)
        self.cli("check")

    def test_accept_gap_is_rejected_when_the_post_failed(self):
        self.start()
        gap = "10.0.0.5:8081/tcp"
        self.cli("scope", "--key", gap)
        self.ask("tc-gap-1", "python3 scripts/ctem-ledger.py accept-gap --service-key %s --reason window closed" % gap, 3)
        self.cli("accept-gap", "--service-key", gap, "--reason", "Engagement window closed before the scan")
        self.log(event="post", toolCallId="tc-gap-1", exitCode=1, epochMs=self.T0 + 1000)
        self.assertIn("consent_ref", self.cli("check", ok=False).stdout)

    def test_accept_gap_without_an_ask_is_refused(self):
        self.start()
        gap = "10.0.0.5:8081/tcp"
        self.cli("scope", "--key", gap)
        self.cli("accept-gap", "--service-key", gap, "--reason", "No approval was ever asked", ok=False)

    def test_declined_ask_is_decided_only_after_the_window(self):
        self.start()
        self.cli("scope", "--key", "10.0.0.5:80/tcp")
        self.cli("add", "--service-key", "10.0.0.5:80/tcp", "--observation", "Service banner lists a legacy cipher suite",
                 "--hypothesis", "Legacy cipher may be negotiable", "--source-ref", REF)
        self.ask("tc-scan-80", "nmap -p 80 --script vuln 10.0.0.5", 2)
        self.cli("update-status", "--id", "H-002", "--status", "not-executed", "--reason", "User declined the script run", ok=False)
        self.log(event="prompt", turn=4, epochMs=self.T0 + 200000)
        self.cli("update-status", "--id", "H-002", "--status", "not-executed", "--reason", "User declined the script run")
        self.assertEqual(self.doc()["rows"][1]["consentRef"], {"kind": "denied", "id": "tc-scan-80"})
        self.cli("check")


class CrossRun(CliCase):
    """Consent decisions recorded in an earlier launcher run stay resolvable for the same assessment session, never for another
    one, and never turn into a grant for new execution."""
    HOOK = os.path.join(REPO, ".ctem", "hooks", "ctem_hook.py")
    GAP = "10.0.0.5:8081/tcp"
    EXPLAIN = ("# CTEM-EXPLAIN\n# WHAT: record that this service was not scanned\n# WHY: the engagement window closed\n"
               "# RISK: none, only the ledger file changes\n# EXPECT: the gap is recorded as accepted\n")

    def setUp(self):
        super().setUp()
        self.runs = os.path.join(self.root, ".ctem", "telemetry")
        self.use_run("run-A")
        with open(self.state, "w") as f:
            f.write("| Field | Value |\n|---|---|\n| Session ID | S-1 |\n| Current Phase | Discovery |\n")

    def use_run(self, name):
        self.env["CTEM_RUN_DIR"] = os.path.join(self.runs, name)
        self.env["COPILOT_HOME"] = os.path.join(self.root, "home-" + name)
        os.makedirs(self.env["CTEM_RUN_DIR"], exist_ok=True)

    def hook(self, event, payload):
        env = dict(self.env, CTEM_HOOKS="1", CTEM_STATE_FILE=self.state)
        p = subprocess.run([sys.executable, self.HOOK, event], input=json.dumps(payload), env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout) if p.stdout.strip() else None

    def approved_gap(self, tid):
        """The real pre hook asks, the CLI records the gap while the call runs, the real post hook closes it (nothing else runs)."""
        cmd = self.EXPLAIN + "python3 scripts/ctem-ledger.py accept-gap --service-key %s --reason window closed" % self.GAP
        out = self.hook("pre", {"sessionId": "cli-1", "toolCallId": tid, "toolName": "bash", "toolArgs": {"command": cmd}, "cwd": self.root})
        self.assertEqual(out["permissionDecision"], "ask")
        self.cli("accept-gap", "--service-key", self.GAP, "--reason", "Engagement window closed before the scan")
        self.hook("post", {"sessionId": "cli-1", "toolCallId": tid, "toolName": "bash",
                           "toolResult": {"resultType": "success", "textResultForLlm": "accepted gap"}})

    def first_run(self):
        self.start("S-1")
        self.cli("scope", "--key", self.GAP)
        self.approved_gap("tc-gap-A")
        self.cli("check")

    def test_records_are_stamped_with_the_assessment_session(self):
        self.first_run()
        with open(os.path.join(self.env["CTEM_RUN_DIR"], "telemetry.jsonl")) as f:
            recs = [json.loads(x) for x in f if x.strip()]
        self.assertTrue(recs)
        self.assertEqual(set(r.get("ctemSessionId") for r in recs), {"S-1"})

    def test_new_run_resolves_the_earlier_runs_consent(self):
        self.first_run()
        self.use_run("run-B")
        self.cli("check")
        self.cli("snapshot", "--phase", "Discovery")
        self.cli("check")

    def test_another_sessions_consent_is_rejected(self):
        self.first_run()
        self.cli("init", "--archive", "--session", "S-2", "--host", "10.0.0.5", ok=False)
        with open(self.state, "w") as f:
            f.write("| Session ID | S-2 |\n| Current Phase | Discovery |\n")
        self.cli("init", "--archive", "--session", "S-2", "--host", "10.0.0.5")
        self.cli("scope", "--key", self.GAP)
        doc = self.doc()
        doc["rows"].append({"id": "H-001", "serviceKey": self.GAP, "observation": "No scan coverage was obtained for this service this session",
                            "hypothesis": "Unknown: no observation is available to form a hypothesis", "sourceRef": None,
                            "status": "deferred-accepted", "reason": "Window closed", "carriedFrom": None,
                            "consentRef": {"kind": "accepted-gap", "id": "tc-gap-A"}})
        with open(self.ledger, "w") as f:
            json.dump(doc, f)
        self.use_run("run-B")
        p = self.cli("check", ok=False)
        self.assertIn("consent_ref", p.stdout)
        self.assertIn("tc-gap-A", p.stdout)

    def test_legacy_unstamped_and_duplicate_records_are_not_evidence(self):
        self.first_run()
        path = os.path.join(self.runs, "run-A", "telemetry.jsonl")
        with open(path) as f:
            recs = [json.loads(x) for x in f if x.strip()]
        for r in recs:
            r.pop("ctemSessionId", None)
        with open(path, "w") as f:
            f.write("".join(json.dumps(r) + "\n" for r in recs))
        self.use_run("run-B")
        self.assertIn("consent_ref", self.cli("check", ok=False).stdout)
        for r in recs:
            r["ctemSessionId"] = "S-1"
        with open(path, "w") as f:
            f.write("".join(json.dumps(r) + "\n" for r in recs))
        self.cli("check")
        os.makedirs(os.path.join(self.runs, "run-C"))
        with open(os.path.join(self.runs, "run-C", "telemetry.jsonl"), "w") as f:
            f.write(json.dumps({"event": "pre_decision", "toolCallId": "tc-gap-A", "decision": "deny", "level": 3, "ctemSessionId": "S-1"}) + "\n")
        self.assertIn("consent_ref", self.cli("check", ok=False).stdout)

    def test_old_consent_is_not_found_for_new_cli_decisions(self):
        self.first_run()
        self.use_run("run-B")
        gap2 = "10.0.0.5:8082/tcp"
        self.cli("scope", "--key", gap2)
        self.cli("accept-gap", "--service-key", gap2, "--reason", "Engagement window closed before the scan", ok=False)

    def test_old_grant_does_not_authorize_new_execution(self):
        lock = os.path.join(self.root, "scope.lock.json")
        with open(lock, "w") as f:
            json.dump({"version": 1, "session_id": "S-1", "locked_at": "2000-01-01T00:00:00Z", "targets": ["10.0.0.5"], "ports": ["22"]}, f)
        self.env["CTEM_SCOPE_LOCK"] = lock
        cmd = ("# CTEM-EXPLAIN\n# WHAT: scan one port\n# WHY: see if ssh answers\n# RISK: low, one probe\n# EXPECT: open or closed\n"
               "nmap -p 22 10.0.0.5")
        pre = {"sessionId": "cli-1", "toolName": "bash", "toolArgs": {"command": cmd}, "cwd": self.root}
        self.assertEqual(self.hook("pre", dict(pre, toolCallId="tc-scan-1"))["permissionDecision"], "ask")
        sdir = os.path.join(self.env["COPILOT_HOME"], "session-state", "cli-1")
        os.makedirs(sdir)
        with open(os.path.join(sdir, "events.jsonl"), "w") as f:
            f.write(json.dumps({"type": "permission.completed", "data": {"toolCallId": "tc-scan-1", "result": {"kind": "approved"}}}) + "\n")
        self.hook("post", {"sessionId": "cli-1", "toolCallId": "tc-scan-1", "toolName": "bash", "toolResult": {"resultType": "success"}})
        self.assertEqual(self.hook("pre", dict(pre, toolCallId="tc-scan-2"))["permissionDecision"], "allow")
        self.use_run("run-B")
        self.assertEqual(self.hook("pre", dict(pre, toolCallId="tc-scan-3"))["permissionDecision"], "ask")


class Minor(CliCase):
    def test_status_cannot_go_back_to_untested(self):
        self.start()
        self.cli("update-status", "--id", "H-001", "--status", "untested", ok=False)

    def test_render_md_lists_a_repeated_ref_once(self):
        self.start()
        self.cli("update-status", "--id", "H-001", "--status", "ruled-out", "--reason", "Default pair rejected by the service", "--evidence", REF)
        self.assertEqual(self.cli("render-md").stdout.count(REF), 1)


class StopGate(CliCase):
    PHASES = "| 1 | Scoping | completed | x | y |\n| 2 | Discovery | %s | x | y |\n| 3 | Prioritization | not_started | - | - |\n"

    def blockers(self, status):
        from ctem_hooks import ledger_checks
        saved = dict(os.environ)
        os.environ.update(self.env, CTEM_LEDGER=self.ledger)
        try:
            return ledger_checks.ledger_blockers(self.PHASES % status, {})
        finally:
            os.environ.clear()
            os.environ.update(saved)

    def test_mid_phase_stop_is_allowed_and_completion_claim_is_blocked(self):
        self.start()
        self.cli("scope", "--key", "10.0.0.5:80/tcp")
        self.assertEqual(self.blockers("in_progress"), [])
        claimed = self.blockers("completed")
        self.assertEqual([c for c, _ in claimed], ["coverage_gap"])
        self.assertIn("ctem-ledger.py", claimed[0][1])
        self.assertNotIn("ctem-state.md", claimed[0][1])

    def test_new_session_after_init_archive_starts_with_clean_hook_state(self):
        from ctem_hooks import ledger_checks
        self.start("S-1")
        self.cli("snapshot", "--phase", "Discovery")
        saved = dict(os.environ)
        os.environ.update(self.env, CTEM_LEDGER=self.ledger)
        try:
            self.assertIsNone(ledger_checks.validate_if_changed())
            self.assertEqual(ledger_checks.ledger_blockers(self.PHASES % "completed", {}), [])
            self.cli("init", "--archive", "--session", "S-2", "--host", "10.0.0.5")
            self.cli("scope", "--key", KEY, "--state", "open", "--probe-ref", REF)
            self.cli("add", "--service-key", KEY, "--observation", "Banner OpenSSH_8.9p1 on connect",
                     "--hypothesis", "Password guessing may succeed", "--source-ref", REF)
            self.assertIsNone(ledger_checks.validate_if_changed())
            self.assertEqual(ledger_checks.ledger_blockers(self.PHASES % "in_progress", {}), [])
        finally:
            os.environ.clear()
            os.environ.update(saved)

    def test_invalid_ledger_blocks_even_mid_phase(self):
        self.start()
        doc = self.doc()
        doc["rows"][0]["observation"] = "insufficient data"
        with open(self.ledger, "w") as f:
            json.dump(doc, f)
        self.assertEqual([c for c, _ in self.blockers("in_progress")], ["filler"])


class Registry(CliCase):
    def test_exposure_is_found_in_the_asset_registry(self):
        from ctem_hooks import ledger
        self.start()
        doc = self.doc()
        doc["rows"][0].update({"status": "verified", "reason": "Default pair accepted by the service", "evidenceRefs": [REF],
                               "independentlyExploitable": True, "exposureId": "EXP-001"})
        ctx = ledger.Context(root=self.root, events=[], state_text="| Session ID | S-1 |")
        self.assertEqual([c for c, _ in ledger.exposure_blockers(doc, ctx)], ["exposure_unregistered"])
        os.makedirs(os.path.join(self.root, "reports", "assets"))
        with open(os.path.join(self.root, "reports", "assets", "host.md"), "w") as f:
            f.write("## Exposure Registry\n| EXP-001 | Default credentials |\n")
        self.assertEqual(ledger.exposure_blockers(doc, ctx), [])


class Filler(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, os.path.join(REPO, ".ctem", "hooks"))
        from ctem_hooks import ledger
        self.f = ledger.is_filler

    def test_real_text_with_filler_words_passes(self):
        for t in ("port open, no data returned", "Login probe returned no results", "Unknown service banner seen on connect",
                  "Tested auth list and none offered"):
            self.assertFalse(self.f(t), t)

    def test_whole_or_leading_filler_is_flagged(self):
        for t in ("none", "N/A", "Unknown", "insufficient data", "Not tested yet", "no results.", "insufficient data to decide"):
            self.assertTrue(self.f(t), t)


if __name__ == "__main__":
    unittest.main()
