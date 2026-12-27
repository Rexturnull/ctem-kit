#!/usr/bin/env python3
"""Run the validator over every case in tests/hooks/fixtures/ledger/ and compare violation codes with expect.json."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures", "ledger")
sys.path.insert(0, os.path.join(HERE, "..", "..", ".ctem", "hooks"))
from ctem_hooks import ledger as L  # noqa: E402
from ctem_hooks.scope import Scope  # noqa: E402

COMMON = os.path.join(FIX, "_common")


def run_case(name):
    d = os.path.join(FIX, name)
    with open(os.path.join(d, "expect.json"), encoding="utf-8") as f:
        exp = json.load(f)
    with open(os.path.join(COMMON, "telemetry.jsonl"), encoding="utf-8") as f:
        events = [json.loads(x) for x in f if x.strip()]
    lock = Scope(exp["lock"]) if exp.get("lock") else None
    ctx = L.Context(root=COMMON, events=events, lock=lock, head=exp.get("head"), state_text=exp.get("stateText"))
    doc, viol = L.load_ledger(os.path.join(d, "ledger.json"))
    if not viol:
        viol = L.validate(doc, ctx, phase=exp.get("phase"), with_exposures=exp.get("exposures", False))
    return sorted(set(c for c, _ in viol)), exp["codes"]


class Conformance(unittest.TestCase):
    pass


def _make(name):
    def t(self):
        got, want = run_case(name)
        self.assertEqual(got, sorted(set(want)), name)
    return t


for _n in sorted(os.listdir(FIX)):
    if not _n.startswith("_"):
        setattr(Conformance, "test_" + _n, _make(_n))

if __name__ == "__main__":
    unittest.main(verbosity=1)
