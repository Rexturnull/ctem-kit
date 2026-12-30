#!/usr/bin/env python3
"""ctem-ledger: the only supported way for the agent to write .ctem/ledger.json (stdlib only, Python 3.9+).

Run it as: python3 scripts/ctem-ledger.py <subcommand> ...
  init         create an empty ledger for the session
  archive      mid-session backup: copy the ledger to reports/sessions/<sessionId>.ledger.json
               (to start a new session use: init --session <id> --host <h> --archive)
  scope        add or update a scope inventory entry (canonical service key and probe state)
  add          add a hypothesis row (status untested)
  supersede    replace a row with a re-probed one: marks the old row superseded and adds the new row carrying from it
  update-status  move a row to a new status with its status-specific fields
  accept-gap   record a user-approved gap (needs the user's per-call approval; the approval becomes the consent ref)
  snapshot     close a phase: runs that phase's acceptance and appends a hash-chained snapshot
  check        validate the ledger and print every problem
  render-md    print the human-readable markdown table for ctem-state.md (a derived view, never validated)
"""
import argparse
import fcntl
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CTEM_REPO_ROOT") or Path(__file__).resolve().parent.parent)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / ".ctem" / "hooks"))

from ctem_hooks import ledger as L  # noqa: E402
from ctem_hooks.common import now_iso, state_file_path  # noqa: E402

PHASES = ("Scoping", "Discovery", "Prioritization", "Validation", "Mobilization")
STATUSES = ("untested", "verified", "ruled-out", "inconclusive", "not-executed", "deferred-accepted", "superseded")


class Fail(Exception):
    pass


PENDING_GAP_IDS = set()


def ctx():
    lock = None
    try:
        from ctem_hooks.scope import Scope
        lock = Scope.load()
    except Exception:  # noqa: BLE001
        pass
    return L.Context(root=ROOT, lock=lock, state_text=state_text(), pending_gap_ids=PENDING_GAP_IDS)


def state_text():
    try:
        return state_file_path().read_text(encoding="utf-8")
    except OSError:
        return None


def load(path):
    doc, errs = L.load_ledger(path)
    if doc is None:
        raise Fail("; ".join(m for _c, m in errs))
    return doc


def save(path, before, after, phase=None):
    """Refuse to write when the change introduces a problem that was not there before; otherwise write atomically."""
    c = ctx()
    old = set(m for _c, m in L.validate(before, c)) if before is not None else set()
    new = [(code, m) for code, m in L.validate(after, c) if m not in old]
    if new:
        raise Fail("not written; this change would introduce:\n" + "\n".join("- [%s] %s" % x for x in new[:15]))
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(after, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, str(path))


class Locked(object):
    def __init__(self, path):
        self.p = str(path) + ".lock"

    def __enter__(self):
        self.fd = os.open(self.p, os.O_CREAT | os.O_RDWR, 0o600)
        fcntl.flock(self.fd, fcntl.LOCK_EX)

    def __exit__(self, *a):
        os.close(self.fd)


def next_id(doc):
    nums = [int(r["id"][2:]) for r in doc["rows"]]
    return "H-%03d" % (max(nums) + 1 if nums else 1)


def row_by_id(doc, hid):
    for r in doc["rows"]:
        if r["id"] == hid:
            return r
    raise Fail("no row %s" % hid)


def archive_path(doc):
    return ROOT / "reports" / "sessions" / ("%s.ledger.json" % doc["sessionId"])


def cmd_archive(a, path, doc):
    dest = archive_path(doc)
    if dest.exists():
        raise Fail("%s already exists; an archived ledger is never overwritten" % dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(str(path), str(dest))
    print("archived", dest)


def cmd_init(a, path):
    doc = {"schemaVersion": 1, "sessionId": a.session, "target": {"host": a.host}, "scope": [], "rows": [], "snapshots": []}
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        save(path, None, doc)
        print("created", path)
        return
    if not a.archive:
        raise Fail("%s already exists. To start a new session run: python3 scripts/ctem-ledger.py init --session %s --host %s --archive"
                   % (path, a.session, a.host))
    with Locked(path):
        old = load(path)
        dest = archive_path(old)
        n = 1
        while dest.exists() and dest.read_bytes() != path.read_bytes():
            n += 1
            dest = dest.with_name("%s.ledger.%d.json" % (old["sessionId"], n))
        if not dest.exists():
            shutil.copyfile(str(path), str(dest))
        aside = str(path) + ".replaced"
        os.replace(str(path), aside)
        try:
            save(path, None, doc)
        except Fail:
            os.replace(aside, str(path))
            raise
    print("created", path, "(previous ledger archived to %s)" % dest)


def cmd_scope(a, path, doc):
    new = json.loads(json.dumps(doc))
    entry = next((e for e in new["scope"] if e["serviceKey"] == a.key), None)
    if entry is None:
        entry = {"serviceKey": a.key, "inScope": a.in_scope or "yes", "probeState": a.state or "unscanned"}
        new["scope"].append(entry)
    else:
        entry["inScope"] = a.in_scope or entry["inScope"]
        entry["probeState"] = a.state or entry["probeState"]
    if a.probe_ref:
        entry["probeRef"] = a.probe_ref
    elif entry["probeState"] == "unscanned":
        entry.pop("probeRef", None)
    save(path, doc, new)
    print("scope", a.key, entry["inScope"], entry["probeState"])


def cmd_add(a, path, doc):
    new = json.loads(json.dumps(doc))
    hid = a.id or next_id(new)
    new["rows"].append({"id": hid, "serviceKey": a.service_key, "observation": a.observation, "hypothesis": a.hypothesis,
                        "sourceRef": a.source_ref, "status": "untested", "carriedFrom": a.carried_from})
    save(path, doc, new)
    print("added", hid)


def cmd_supersede(a, path, doc):
    new = json.loads(json.dumps(doc))
    old = row_by_id(new, a.id)
    if old["status"] == "superseded":
        raise Fail("%s is already superseded" % a.id)
    hid = a.new_id or next_id(new)
    old.update({"status": "superseded", "reason": a.reason, "supersededBy": [hid]})
    new["rows"].append({"id": hid, "serviceKey": a.service_key or old["serviceKey"], "observation": a.observation, "hypothesis": a.hypothesis,
                        "sourceRef": a.source_ref, "status": "untested", "carriedFrom": a.id})
    save(path, doc, new)
    print(hid)


def cmd_update(a, path, doc):
    new = json.loads(json.dumps(doc))
    r = row_by_id(new, a.id)
    if a.status == "deferred-accepted":
        raise Fail("use 'accept-gap' for deferred-accepted: it needs the user's approval")
    if a.status == "untested":
        raise Fail("a row never goes back to untested; use 'supersede' to re-probe it with a new row")
    r["status"] = a.status
    if a.reason:
        r["reason"] = a.reason
    if a.evidence:
        r["evidenceRefs"] = list(a.evidence)
    if a.independent is not None:
        r["independentlyExploitable"] = a.independent == "true"
    if a.exposure:
        r["exposureId"] = a.exposure
    if a.superseded_by:
        r["supersededBy"] = [x.strip() for x in a.superseded_by.split(",") if x.strip()]
    if a.status == "not-executed":
        tid = L.find_consent(new_consent_events(doc), "denied", r["serviceKey"], r["id"], L.consent_ids_used(doc, r["id"]))
        if not tid:
            raise Fail("no recorded declined or denied command for %s or %s; a not-executed row needs one" % (r["id"], r["serviceKey"]))
        r["consentRef"] = {"kind": "denied", "id": tid}
    save(path, doc, new)
    print("updated", a.id, a.status)


def new_consent_events(doc):
    """A new consent is looked up in the current run only (earlier runs are audit evidence, never a fresh decision)."""
    return L.read_events(doc["sessionId"], root=ROOT, earlier_runs=False)


def pending_gap_call(doc, service_key, hid, exclude=()):
    events = new_consent_events(doc)
    best = None
    for tid, c in L.tool_calls(events).items():
        pre = c.get("pre") or {}
        if (tid not in exclude and not c.get("post") and pre.get("decision") == "ask" and "ctem-ledger.py accept-gap" in (pre.get("command") or "")
                and L.bound_to(c, service_key, hid)):
            if best is None or c["idx"] > best[1]:
                best = (tid, c["idx"])
    return best[0] if best else None


def cmd_accept_gap(a, path, doc):
    new = json.loads(json.dumps(doc))
    row = row_by_id(new, a.id) if a.id and any(r["id"] == a.id for r in new["rows"]) else None
    hid = row["id"] if row else (a.id or next_id(new))
    key = row["serviceKey"] if row else a.service_key
    if not key:
        raise Fail("--service-key is required when the row does not exist yet")
    tid = pending_gap_call(new, key, hid, L.consent_ids_used(new, hid))
    if not tid:
        raise Fail("no recorded user approval for this accept-gap call; the hook must have asked the user and recorded the approval")
    ref = {"kind": "accepted-gap", "id": tid}
    PENDING_GAP_IDS.add(tid)
    if row is None:
        row = {"id": hid, "serviceKey": key, "observation": "No scan coverage was obtained for this service this session",
               "hypothesis": "Unknown: no observation is available to form a hypothesis", "sourceRef": None, "status": "untested", "carriedFrom": None}
        new["rows"].append(row)
    row.update({"status": "deferred-accepted", "reason": a.reason, "consentRef": ref})
    save(path, doc, new)
    print("accepted gap", hid, key)


def cmd_snapshot(a, path, doc):
    errs = L.validate(doc, ctx(), phase=a.phase)
    if errs:
        raise Fail("phase %s acceptance failed; no snapshot written:\n%s" % (a.phase, "\n".join("- [%s] %s" % e for e in errs[:20])))
    new = json.loads(json.dumps(doc))
    prev = new["snapshots"][-1]["digest"] if new["snapshots"] else "genesis"
    snap = {"seq": len(new["snapshots"]) + 1, "phase": a.phase, "takenAt": now_iso(), "rows": L.snapshot_rows(new["rows"]), "prevDigest": prev}
    snap["digest"] = L.snapshot_digest(prev, snap)
    new["snapshots"].append(snap)
    save(path, doc, new)
    cov = L.coverage(new, ctx())
    print("snapshot", snap["seq"], a.phase, "source-reference coverage:", {k: (len(v) if isinstance(v, list) else v) for k, v in cov.items()})


def cmd_check(a, path, doc):
    errs = L.validate(doc, ctx(), phase=a.phase, with_exposures=True)
    for e in errs:
        print("[%s] %s" % e)
    cov = L.coverage(doc, ctx()) if not any(c == "schema" for c, _ in errs) else None
    if cov:
        print("source-reference coverage:", {k: (len(v) if isinstance(v, list) else v) for k, v in cov.items()})
    if errs:
        raise Fail("%d problem(s)" % len(errs))
    print("ok")


def _cell(s):
    return str(s if s is not None else "").replace("|", "\\|").replace("\r", " ").replace("\n", "; ")


def cmd_render(a, path, doc):
    print("| Hyp ID | Service Key | Observation | Hypothesis | Status | Reason | Evidence | Carried From |")
    print("|--------|-------------|-------------|------------|--------|--------|----------|--------------|")
    for r in doc["rows"]:
        ev = ", ".join(dict.fromkeys(x for x in [r.get("sourceRef")] + r.get("evidenceRefs", []) if x))
        extra = " (%s)" % r["exposureId"] if r.get("exposureId") else ""
        print("| %s |" % " | ".join(_cell(x) for x in (r["id"], r["serviceKey"], r["observation"], r["hypothesis"], r["status"],
                                                        (r.get("reason") or "") + extra, ev, r.get("carriedFrom") or "")))
    cov = L.coverage(doc, ctx())
    print("\n<!-- derived view of .ctem/ledger.json; source-reference coverage: %d/%d referenced, %d probed closed/filtered, %d accepted gap, %d uncovered -->" % (
        len(cov["referenced"]), cov["denominator"], len(cov["probed_no_open"]), len(cov["accepted_gap"]), len(cov["uncovered"])))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ctem-ledger", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ledger", default=os.environ.get("CTEM_LEDGER") or str(ROOT / ".ctem" / "ledger.json"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init")
    p.add_argument("--session", required=True)
    p.add_argument("--host", required=True)
    p.add_argument("--archive", action="store_true", help="archive the existing ledger to reports/sessions/ and replace it")
    sub.add_parser("archive")
    p = sub.add_parser("scope")
    p.add_argument("--key", required=True)
    p.add_argument("--in-scope", choices=["yes", "user-added", "no", "unexpected"])
    p.add_argument("--state", choices=["open", "closed", "filtered", "unscanned"])
    p.add_argument("--probe-ref")
    p = sub.add_parser("add")
    p.add_argument("--id")
    p.add_argument("--service-key", required=True)
    p.add_argument("--observation", required=True)
    p.add_argument("--hypothesis", required=True)
    p.add_argument("--source-ref", required=True)
    p.add_argument("--carried-from")
    p = sub.add_parser("supersede")
    p.add_argument("--id", required=True, help="the old row to supersede")
    p.add_argument("--reason", required=True)
    p.add_argument("--new-id")
    p.add_argument("--service-key", help="defaults to the old row's service key")
    p.add_argument("--observation", required=True)
    p.add_argument("--hypothesis", required=True)
    p.add_argument("--source-ref", required=True)
    p = sub.add_parser("update-status")
    p.add_argument("--id", required=True)
    p.add_argument("--status", required=True, choices=STATUSES)
    p.add_argument("--reason")
    p.add_argument("--evidence", action="append")
    p.add_argument("--independent", choices=["true", "false"])
    p.add_argument("--exposure")
    p.add_argument("--superseded-by")
    p = sub.add_parser("accept-gap")
    p.add_argument("--id")
    p.add_argument("--service-key")
    p.add_argument("--reason", required=True)
    p = sub.add_parser("snapshot")
    p.add_argument("--phase", required=True, choices=PHASES)
    p = sub.add_parser("check")
    p.add_argument("--phase", choices=PHASES)
    sub.add_parser("render-md")
    a = ap.parse_args(argv)
    path = Path(a.ledger)
    try:
        if a.cmd == "init":
            cmd_init(a, path)
            return 0
        with Locked(path):
            doc = load(path)
            {"scope": cmd_scope, "add": cmd_add, "supersede": cmd_supersede, "update-status": cmd_update, "accept-gap": cmd_accept_gap,
             "archive": cmd_archive, "snapshot": cmd_snapshot, "check": cmd_check, "render-md": cmd_render}[a.cmd](a, path, doc)
        return 0
    except Fail as e:
        print("ctem-ledger: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
