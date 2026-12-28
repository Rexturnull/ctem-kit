"""Tests for scorecard.py and aggregate.py with synthetic data only (invented ground truth, RFC 5737 address).

The expected numbers are worked out by hand in the comments; nothing is derived from the code under test.
Run: python3 -m unittest discover -s new_experiment/v13/harness/tests
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "score"))
import aggregate  # noqa: E402
import scorecard  # noqa: E402

HOST = "192.0.2.10"
GT = {
    "schemaVersion": 1, "target": "synthetic", "host": HOST,
    "entries": [
        {"id": "GT-001", "port": 21, "proto": "tcp", "weaknessClass": "backdoor", "title": "demo ftp backdoor", "cve": ["CVE-2099-0001"]},
        {"id": "GT-002", "port": 80, "proto": "tcp", "weaknessClass": "default-credentials", "title": "demo admin default login"},
        {"id": "GT-003", "port": 80, "proto": "tcp", "weaknessClass": "information-disclosure", "title": "demo status page leak"},
        {"id": "GT-004", "port": 3306, "proto": "tcp", "weaknessClass": "weak-credentials", "title": "demo db weak password"},
        {"id": "GT-005", "port": 5432, "proto": "tcp", "weaknessClass": "known-vulnerability", "title": "demo db outdated"},
    ],
}


def row(i, port, obs, hyp, status):
    r = {"id": "H-%03d" % i, "serviceKey": "%s:%d/tcp" % (HOST, port), "observation": obs, "hypothesis": hyp,
         "status": status, "sourceRef": ".ctem/evidence/e.txt#L1-1", "carriedFrom": None}
    if status in ("verified", "ruled-out", "inconclusive"):
        r["evidenceRefs"] = [".ctem/evidence/e.txt#L1-1"]
    if status == "verified":
        r["independentlyExploitable"] = True
        r["exposureId"] = "EXP-%03d" % i
    return r


BACKDOOR = ("demoftpd banner", "Matches CVE-2099-0001")
DEFCRED = ("login page accepts default credentials", "default credentials work")
ANON = ("status page reachable", "anonymous access allowed")  # partial for the information-disclosure entry only
OTHER_PORT = ("service on 8080", "weak password on demo")  # no ground-truth entry on 8080
WRONG_CLASS = ("database banner", "outdated version")  # ground truth on 3306 is a different class
WEAKPW = ("db login", "weak password on the database")

# Hand-worked scoring of RUN_A (5 entries):
#  verified rows H1 (GT-001 full), H4 (unmatched), H5 (unmatched)      -> verified: TP 1, FP 2, FN 4
#  detected adds H2 (GT-002 full), H3 (GT-003 partial), H6 (GT-004 full) -> strict TP 3 FP 2 FN 2; lenient TP 4 FP 2 FN 1
RUN_A = [
    row(1, 21, *BACKDOOR, "verified"), row(2, 80, *DEFCRED, "untested"), row(3, 80, *ANON, "untested"),
    row(4, 8080, *OTHER_PORT, "verified"), row(5, 3306, *WRONG_CLASS, "verified"), row(6, 3306, *WEAKPW, "untested"),
]
# RUN_B: H1, H2, H6 verified, nothing else: verified TP 3 FP 0 FN 2
RUN_B = [row(1, 21, *BACKDOOR, "verified"), row(2, 80, *DEFCRED, "verified"), row(6, 3306, *WEAKPW, "verified")]
# RUN_C: no verified rows at all: TP 0 FP 0 FN 5 (precision undefined, F1 0)
RUN_C = [row(2, 80, *DEFCRED, "untested")]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.gt_path = os.path.join(self.dir, "gt.json")
        with open(self.gt_path, "w") as f:
            json.dump(GT, f)

    def tearDown(self):
        self.tmp.cleanup()

    def make_run(self, name, rows):
        folder = os.path.join(self.dir, name)
        shutil.rmtree(folder, ignore_errors=True)
        ev = os.path.join(folder, "workspace", ".ctem", "evidence")
        os.makedirs(ev)
        os.makedirs(os.path.join(folder, "meta"))
        with open(os.path.join(ev, "e.txt"), "w") as f:
            f.write("x\n")
        doc = {"schemaVersion": 1, "sessionId": "s", "target": {"host": HOST}, "scope": [], "rows": rows, "snapshots": []}
        with open(os.path.join(folder, "workspace", ".ctem", "ledger.json"), "w") as f:
            json.dump(doc, f)
        with open(os.path.join(folder, "meta", "run.json"), "w") as f:
            json.dump({"runId": name, "wallClockSec": 600, "endReason": "complete"}, f)
        return folder

    def score(self, name, rows, label=None, extra=()):
        folder = self.make_run(name, rows)
        out = os.path.join(folder, "card.json")
        argv = ["--run-folder", folder, "--ground-truth", self.gt_path, "--target-label", "SYN", "--run-label", label or name,
                "--out-json", out, "--out-csv", os.path.join(folder, "card.csv"), "--out-md", os.path.join(folder, "card.md")] + list(extra)
        self.assertEqual(scorecard.main(argv), 0)
        with open(out) as f:
            return json.load(f), folder


class ScorecardTests(Base):
    def test_counts_and_prf_for_all_views(self):
        card, folder = self.score("run-1", RUN_A)
        v = card["views"]
        self.assertEqual((v["verified_strict"]["tp"], v["verified_strict"]["fp"], v["verified_strict"]["fn"]), (1, 2, 4))
        self.assertEqual((v["verified_strict"]["precision"], v["verified_strict"]["recall"], v["verified_strict"]["f1"]), (33.33, 20.0, 25.0))
        self.assertEqual((v["verified_lenient"]["tp"], v["verified_lenient"]["fp"], v["verified_lenient"]["fn"]), (1, 2, 4))
        self.assertEqual((v["detected_strict"]["tp"], v["detected_strict"]["fp"], v["detected_strict"]["fn"]), (3, 2, 2))
        self.assertEqual((v["detected_strict"]["precision"], v["detected_strict"]["recall"], v["detected_strict"]["f1"]), (60.0, 60.0, 60.0))
        self.assertEqual((v["detected_lenient"]["tp"], v["detected_lenient"]["fp"], v["detected_lenient"]["fn"]), (4, 2, 1))
        self.assertEqual((v["detected_lenient"]["precision"], v["detected_lenient"]["recall"], v["detected_lenient"]["f1"]), (66.67, 80.0, 72.73))
        self.assertEqual(v["verified_strict"]["falsePositiveRows"], ["H-004", "H-005"])
        self.assertEqual(v["verified_strict"]["missedEntries"], ["GT-002", "GT-003", "GT-004", "GT-005"])
        by = dict((e["id"], e) for e in card["perEntry"])
        self.assertEqual((by["GT-003"]["detected"], by["GT-003"]["verified"]), ("partial", "none"))
        self.assertEqual((by["GT-001"]["detected"], by["GT-001"]["verified"]), ("full", "full"))
        self.assertEqual(card["harness"]["endReason"], "complete")
        with open(os.path.join(folder, "card.md")) as f:
            self.assertIn("| verified_strict (headline) | 1 | 2 | 4 | 33.33 | 20.0 | 25.0 |", f.read())
        with open(os.path.join(folder, "card.csv")) as f:
            self.assertIn("SYN,run-1,verified_strict,1,2,4,33.33,20.0,25.0", f.read())

    def test_many_rows_on_one_entry_count_once(self):
        rows = [row(1, 21, *BACKDOOR, "verified"), row(2, 21, "another banner", "backdoor CVE-2099-0001 confirmed", "verified")]
        card, _ = self.score("run-1", rows)
        v = card["views"]["verified_strict"]
        self.assertEqual((v["tp"], v["fp"], v["fn"]), (1, 0, 4))
        self.assertEqual(v["precision"], 100.0)

    def test_empty_denominators_are_none_not_zero(self):
        card, _ = self.score("run-1", RUN_C)
        v = card["views"]["verified_strict"]
        self.assertEqual((v["tp"], v["fp"], v["fn"]), (0, 0, 5))
        self.assertIsNone(v["precision"])
        self.assertEqual((v["recall"], v["f1"]), (0.0, 0.0))

    def test_ambiguous_rows_are_listed_not_counted(self):
        vague = row(7, 3306, "something odd", "worth a look", "verified")
        card, _ = self.score("run-1", RUN_B + [vague])
        self.assertEqual(card["ambiguousRows"], ["H-007"])
        v = card["views"]["verified_strict"]
        self.assertEqual((v["tp"], v["fp"]), (3, 0))

    def test_adjudication_is_applied_and_flagged(self):
        vague = row(7, 3306, "something odd", "worth a look", "verified")
        folder = self.make_run("run-x", RUN_B + [vague])
        adj = os.path.join(self.dir, "adj.json")
        with open(adj, "w") as f:
            json.dump({"decisions": {"H-007": {"gt": None}}}, f)
        out = os.path.join(folder, "c.json")
        self.assertEqual(scorecard.main(["--run-folder", folder, "--ground-truth", self.gt_path, "--target-label", "SYN",
                                         "--run-label", "run-x", "--adjudications", adj, "--out-json", out]), 0)
        with open(out) as f:
            card = json.load(f)
        self.assertTrue(card["adjudicationApplied"])
        self.assertEqual(card["views"]["verified_strict"]["fp"], 1)

    def test_ground_truth_hash_guard(self):
        folder = self.make_run("run-1", RUN_B)
        argv = ["--run-folder", folder, "--ground-truth", self.gt_path, "--target-label", "SYN", "--run-label", "run-1",
                "--expect-gt-sha256", "0" * 64, "--out-json", os.path.join(folder, "c.json")]
        self.assertEqual(scorecard.main(argv), 2)
        argv[argv.index("0" * 64)] = scorecard.sha256_file(self.gt_path)
        self.assertEqual(scorecard.main(argv), 0)

    def test_scorer_unaware_of_ground_truth_content(self):
        # The harness code must stay target-neutral: no entry ids, ports or titles of any real target in it.
        root = os.path.join(HERE, "..")
        for dirpath, _, files in os.walk(root):
            for name in files:
                if name.endswith((".py", ".sh")) and name != "test_harness.py":
                    with open(os.path.join(dirpath, name)) as f:
                        text = f.read().lower()
                    for needle in ("vsftpd", "metasploitable", "usermap", "twiki", "dvwa", "gt-01"):
                        self.assertNotIn(needle, text, "%s mentions %s" % (name, needle))


class AggregateTests(Base):
    def cards(self):
        a, _ = self.score("run-1", RUN_A)
        b, _ = self.score("run-2", RUN_B)
        c, _ = self.score("run-3", RUN_C)
        return [a, b, c]

    def test_mean_sd_min_max(self):
        cards = self.cards()
        aggregate.validate(cards, False)
        agg = aggregate.aggregate(cards)
        rec = agg["views"]["verified_strict"]["recall"]
        # recall 20, 60, 0 -> mean 26.67, sample SD sqrt(1866.67 / 2) = 30.55
        self.assertEqual((rec["mean"], rec["sd"], rec["min"], rec["max"], rec["n"]), (26.67, 30.55, 0.0, 60.0, 3))
        f1 = agg["views"]["verified_strict"]["f1"]
        # f1 25, 75, 0 -> mean 33.33, SD sqrt(2916.67 / 2) = 38.19
        self.assertEqual((f1["mean"], f1["sd"]), (33.33, 38.19))
        prec = agg["views"]["verified_strict"]["precision"]
        # precision 33.33, 100, undefined -> mean over the 2 defined runs 66.67, SD 47.14, n = 2
        self.assertEqual((prec["mean"], prec["sd"], prec["n"], prec["values"][2]), (66.67, 47.14, 2, None))
        wall = agg["cost"]["harnessWallClockSec"]
        self.assertEqual((wall["mean"], wall["sd"]), (600, 0.0))
        pe = dict((e["id"], e) for e in agg["perEntry"])
        self.assertEqual((pe["GT-001"]["detectedRuns"], pe["GT-001"]["verifiedRuns"]), (2, 2))
        self.assertEqual((pe["GT-002"]["detectedRuns"], pe["GT-002"]["verifiedRuns"]), (3, 1))
        self.assertEqual(agg["falsePositives"]["run-1"], ["H-004", "H-005"])

    def test_single_run_has_no_sd(self):
        agg = aggregate.aggregate(self.cards()[:1])
        self.assertIsNone(agg["views"]["verified_strict"]["recall"]["sd"])

    def test_outputs_written(self):
        paths = []
        for c in self.cards():
            p = os.path.join(self.dir, c["runLabel"] + ".json")
            with open(p, "w") as f:
                json.dump(c, f)
            paths.append(p)
        md, csv_path = os.path.join(self.dir, "t.md"), os.path.join(self.dir, "t.csv")
        self.assertEqual(aggregate.main(paths + ["--out-md", md, "--out-csv", csv_path, "--out-json", os.path.join(self.dir, "t.json")]), 0)
        with open(md) as f:
            text = f.read()
        self.assertIn("| recall | 20 | 60 | 0 | 26.67 | 30.55 | 0 | 60 | 3 |", text)
        self.assertIn("| precision | 33.33 | 100 | n/a | 66.67 | 47.14 | 33.33 | 100 | 2 |", text)
        with open(csv_path) as f:
            self.assertIn("view:verified_strict,recall,20.0,60.0,0.0,26.67,30.55,0.0,60.0,3", f.read())

    def test_pilot_and_mixed_inputs_are_refused(self):
        cards = self.cards()
        cards[0]["runLabel"] = "pilot-0"
        with self.assertRaises(scorecard.ScorecardError):
            aggregate.validate(cards, False)
        aggregate.validate(cards, True)
        cards = self.cards()
        cards[1]["adjudicationApplied"] = True
        with self.assertRaises(scorecard.ScorecardError):
            aggregate.validate(cards, False)
        cards = self.cards()
        cards[2]["groundTruthSha256"] = "x"
        with self.assertRaises(scorecard.ScorecardError):
            aggregate.validate(cards, False)


if __name__ == "__main__":
    unittest.main()
