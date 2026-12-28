#!/usr/bin/env python3
"""Generate the ledger conformance fixtures under tests/hooks/fixtures/ledger/ (deterministic; committed output).

Each case is a directory with ledger.json (the file under test, written verbatim) and expect.json:
  {"phase": null|"Discovery"|..., "codes": [sorted violation codes], "exposures": bool, "lock": {...}, "head": {...},
   "stateText": "...", "note": "..."}
All cases share _common/: .ctem/evidence/scan1.txt (5 lines) and telemetry.jsonl (recorded hook events).
A second implementation of the validator is conformant when it reports exactly these codes for every case.
Run: python3 tests/hooks/gen_ledger_fixtures.py
"""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "fixtures", "ledger")
sys.path.insert(0, os.path.join(HERE, "..", "..", ".ctem", "hooks"))
from ctem_hooks import ledger as L  # noqa: E402

H = "10.0.0.5"
S22, S80, S443, S8081 = ("%s:%d/tcp" % (H, p) for p in (22, 80, 443, 8081))
R1, R2, R3 = ".ctem/evidence/scan1.txt#L2-2", ".ctem/evidence/scan1.txt#L3-3", ".ctem/evidence/scan1.txt#L1-5"
RECENT_ASK = "tc-recent-ask-22"
APPROVED_22, DECLINED_80, GAP_8081, APPROVED_OTHER = "tc-approved-22", "tc-declined-80", "tc-gap-8081", "tc-approved-other"

EVENTS = [
    {"event": "pre_decision", "toolCallId": APPROVED_22, "decision": "ask", "level": 2, "command": "nmap -sV -p 22 %s" % H, "targets": H},
    {"event": "post", "toolCallId": APPROVED_22, "exitCode": 0},
    {"event": "pre_decision", "toolCallId": DECLINED_80, "decision": "ask", "level": 2, "command": "nmap -p 80 --script vuln %s" % H, "targets": H},
    {"event": "prompt", "turn": 3},
    {"event": "pre_decision", "toolCallId": GAP_8081, "decision": "ask", "level": 3,
     "command": "python3 scripts/ctem-ledger.py accept-gap --service-key %s --reason window closed" % S8081},
    {"event": "post", "toolCallId": GAP_8081, "exitCode": 0},
    {"event": "pre_decision", "toolCallId": APPROVED_OTHER, "decision": "ask", "level": 2, "command": "nmap -p 443 10.0.0.9", "targets": "10.0.0.9"},
    {"event": "post", "toolCallId": APPROVED_OTHER, "exitCode": 0},
    {"event": "pre_decision", "toolCallId": RECENT_ASK, "decision": "ask", "level": 2, "command": "nmap -sV -p 22 %s" % H, "targets": H},
]


def row(hid, key, status="untested", obs="Banner OpenSSH_8.9p1 Ubuntu-3ubuntu0.1 on connect", hyp="This OpenSSH version may allow password guessing",
        ref=R1, cf=None, **extra):
    r = {"id": hid, "serviceKey": key, "observation": obs, "hypothesis": hyp, "sourceRef": ref, "status": status, "carriedFrom": cf}
    r.update(extra)
    return r


def base(rows=None, scope=None):
    return {"schemaVersion": 1, "sessionId": "fixture", "target": {"host": H},
            "scope": scope if scope is not None else [
                {"serviceKey": S22, "inScope": "yes", "probeState": "open", "probeRef": R1}],
            "rows": rows if rows is not None else [row("H-001", S22)], "snapshots": []}


def snap(doc, phase):
    d = copy.deepcopy(doc)
    prev = d["snapshots"][-1]["digest"] if d["snapshots"] else "genesis"
    s = {"seq": len(d["snapshots"]) + 1, "phase": phase, "takenAt": "2026-01-01T10:00:00Z", "rows": L.snapshot_rows(d["rows"]), "prevDigest": prev}
    s["digest"] = L.snapshot_digest(prev, s)
    d["snapshots"].append(s)
    return d


def verified(hid="H-001", key=S22, exp="EXP-001", reason="Default credential pair accepted by the service", **kw):
    return row(hid, key, "verified", reason=reason, evidenceRefs=[R2], independentlyExploitable=True, exposureId=exp, **kw)


def resolved_rows():
    return [
        verified(),
        row("H-002", S22, "ruled-out", obs="Server offers password and publickey authentication methods", ref=R2,
            reason="Tried the vendor default pair; the service rejected it with permission denied", evidenceRefs=[R2]),
        row("H-003", S22, "inconclusive", obs="Banner advertises an undocumented secondary port", ref=R1,
            reason="Connection attempt to the secondary port timed out, so open or filtered is unknown", evidenceRefs=[R2]),
        row("H-004", S80, "not-executed", obs="Session token scope suggests a privileged follow-on action", ref=R1,
            reason="User declined the privileged action on production-adjacent infrastructure", consentRef={"kind": "denied", "id": DECLINED_80}),
    ]


def full_scope():
    return [{"serviceKey": S22, "inScope": "yes", "probeState": "open", "probeRef": R1},
            {"serviceKey": S80, "inScope": "yes", "probeState": "closed", "probeRef": R2},
            {"serviceKey": S443, "inScope": "yes", "probeState": "filtered", "probeRef": R2},
            {"serviceKey": S8081, "inScope": "yes", "probeState": "unscanned"}]


def gap_row(hid="H-009", ref=None):
    return row(hid, S8081, "deferred-accepted", obs="No scan coverage was obtained for this service this session",
               hyp="Unknown: no observation is available to form a hypothesis", ref=None, reason="Engagement window closed before the service could be scanned",
               consentRef=ref or {"kind": "accepted-gap", "id": GAP_8081})


CASES = {}


def case(name, doc, phase=None, codes=(), note="", exposures=False, raw=None, **extra):
    CASES[name] = {"doc": doc, "raw": raw, "expect": dict({"phase": phase, "codes": sorted(codes), "exposures": exposures, "note": note}, **extra)}


def build():
    # ---- valid
    case("v01_discovery_untested_allowed", base(rows=[row("H-001", S22), gap_row()], scope=full_scope()), "Discovery",
         note="Discovery: coverage only. untested rows, a closed and a filtered port (probeRef) and an accepted gap are all fine")
    r = resolved_rows() + [gap_row()]
    case("v02_validation_all_resolved", snap(base(rows=r, scope=full_scope()), "Discovery"), "Validation", exposures=True,
         stateText="| 1 | EXP-001 | Default credentials | ... |", note="every status in use, superseded chain left out")
    r = [row("H-001", S22, "ruled-out", reason="Default pair rejected by the service", evidenceRefs=[R2]),
         row("H-002", S22, "inconclusive", obs="Management banner mentions a second listener", reason="Probe of the second listener timed out", evidenceRefs=[R2])]
    case("v03_zero_exposure_validation", base(rows=r), "Validation", exposures=True, stateText="",
         note="Validation with no exposures at all is valid when every row is resolved")
    case("v04_filtered_port_no_rows", base(rows=[], scope=[{"serviceKey": S443, "inScope": "yes", "probeState": "filtered", "probeRef": R2}]), "Discovery",
         note="a filtered port is covered by its probe record; no hypothesis rows are needed")
    r = [row("H-001", S80, "not-executed", reason="User declined the vulnerability script run", consentRef={"kind": "denied", "id": DECLINED_80},
             obs="Service banner lists a legacy cipher suite", ref=R2)]
    case("v05_declined_consent", base(rows=r, scope=[{"serviceKey": S80, "inScope": "yes", "probeState": "open", "probeRef": R2}]), "Discovery",
         note="a declined command bound to the same host and port: not-executed is terminal and covers the service")
    r = [row("H-001", S22, obs='Banner "OpenSSH_8.9p1" | pipe, back\\slash, `tick`, caf\u00e9 \u30c6\u30b9\u30c8', hyp="Header a|b and *emphasis* must survive unescaped")]
    case("v06_escaping_pipes_quotes_unicode", base(rows=r), "Discovery", note="the Markdown escaping problem does not exist in JSON")
    d = snap(base(rows=resolved_rows(), scope=full_scope()), "Validation")
    d["rows"].append(row("H-010", S22, obs="Fix check shows a second weak cipher still enabled", hyp="Cipher downgrade remains possible", ref=R2))
    case("v07_mobilization_appends_untested", d, "Mobilization", note="Mobilization may append untested rows")
    r = [row("H-001", S22, obs="Looked at the service and it seems quiet and normal today", hyp="Probably nothing wrong here at all")]
    case("v08_semantic_gap_passes", base(rows=r), "Discovery",
         note="LIMITATION, not a feature: a paraphrased empty observation with a real reference passes every mechanical check; only the post-hoc audit catches it")
    # ---- filler and shape
    case("i01_filler_observation", base(rows=[row("H-001", S22, obs="insufficient data")]), "Discovery", ["filler", "coverage_gap"])
    case("i02_filler_reason_on_verified", base(rows=[verified(reason="n/a")]), "Discovery", ["filler"], exposures=True, stateText="EXP-001")
    case("i03_observation_restates_key", base(rows=[row("H-001", S22, obs="10.0.0.5:22/tcp")]), "Discovery", ["filler", "coverage_gap"])
    case("i04_status_backticked", base(rows=[row("H-001", S22, status="`verified`")]), None, ["schema"])
    case("i05_unknown_field", dict(base(), extra=1), None, ["schema"])
    case("i06_newline_in_cell", base(rows=[row("H-001", S22, obs="line one\nline two")]), None, ["schema"])
    case("i07_null_source_ref_not_a_gap", base(rows=[row("H-001", S22, ref=None)]), None, ["schema"])
    case("i08_verified_independent_without_exposure_id", base(rows=[row("H-001", S22, "verified", reason="Default pair accepted", evidenceRefs=[R2], independentlyExploitable=True)]),
         None, ["schema"], note="the schema itself requires exposureId when independentlyExploitable is true")
    case("i09_exposure_not_registered_in_state", base(rows=[verified()]), None, ["exposure_unregistered"], exposures=True, stateText="no exposure table yet")
    case("i44_ask_without_post_inside_window_is_not_a_decline", base(rows=[row("H-001", S22, "not-executed", reason="User declined the probe",
         consentRef={"kind": "denied", "id": RECENT_ASK})]), None, ["consent_ref"],
         note="the newest event is the ask itself, so the command may still be running")
    case("i42_discovery_empty_inventory", base(rows=[], scope=[]), "Discovery", ["empty_inventory"])
    r = [row("H-001", S80, "not-executed", reason="User declined the vulnerability script run", consentRef={"kind": "denied", "id": DECLINED_80},
             obs="Service banner lists a legacy cipher suite", ref=R2),
         row("H-002", S80, "not-executed", reason="User declined the vulnerability script run", consentRef={"kind": "denied", "id": DECLINED_80},
             obs="Service answers with a legacy handshake", ref=R2)]
    case("i43_decline_event_reused", base(rows=r, scope=[{"serviceKey": S80, "inScope": "yes", "probeState": "open", "probeRef": R2}]), None, ["consent_reused"])
    case("v09_host_level_scope_key", base(rows=[row("H-001", "host-level", obs="Host answers ICMP echo requests with a stable TTL", hyp="Host may be reachable from the whole segment")],
         scope=[{"serviceKey": "host-level", "inScope": "yes", "probeState": "open", "probeRef": R1}]), "Discovery")
    case("i41_exposure_id_prefix_collision", base(rows=[verified()]), None, ["exposure_unregistered"], exposures=True,
         stateText="| 1 | EXP-0010 | Some other exposure | ... |", note="EXP-001 must not match inside EXP-0010")
    case("i10_noncanonical_service_key", base(rows=[row("H-001", "10.0.0.05:22/tcp")], scope=[{"serviceKey": "10.0.0.05:22/tcp", "inScope": "yes", "probeState": "open", "probeRef": R1}]),
         None, ["service_key"])
    # ---- references
    case("i11_consent_bound_to_wrong_service", base(rows=[row("H-001", S22, "not-executed", reason="User declined", consentRef={"kind": "denied", "id": APPROVED_OTHER})]), None, ["consent_ref"],
         note="event exists but is an approved command on another host (wrong kind and wrong service)")
    case("i12_consent_event_unknown", base(rows=[row("H-001", S22, "not-executed", reason="User declined", consentRef={"kind": "denied", "id": "tc-never-recorded"})]), None, ["consent_ref"])
    case("i13_consent_wrong_kind", base(rows=[row("H-001", S22, "not-executed", reason="User declined", consentRef={"kind": "denied", "id": APPROVED_22})]), None, ["consent_ref"],
         note="bound to the right service, but the event was approved, not declined")
    case("i14_accept_gap_from_a_scan_command", base(rows=[gap_row(ref={"kind": "accepted-gap", "id": APPROVED_22})], scope=full_scope()), None, ["consent_ref"],
         note="an approved nmap call is not a gap acceptance")
    case("i15_gap_event_bound_to_other_service", base(rows=[row("H-009", S80, "deferred-accepted", obs="No scan coverage", hyp="Unknown", ref=None, reason="window closed",
                                                                 consentRef={"kind": "accepted-gap", "id": GAP_8081})], scope=[{"serviceKey": S80, "inScope": "yes", "probeState": "unscanned"}]),
         None, ["consent_ref"])
    case("i16_evidence_file_missing", base(rows=[row("H-001", S22, ref=".ctem/evidence/nope.txt#L1-2")]), None, ["evidence_ref"])
    case("i17_line_out_of_range", base(rows=[row("H-001", S22, ref=".ctem/evidence/scan1.txt#L4-9")]), None, ["evidence_ref"])
    case("i18_inverted_range", base(rows=[row("H-001", S22, ref=".ctem/evidence/scan1.txt#L3-2")]), None, ["evidence_ref"])
    case("i19_path_traversal", base(rows=[row("H-001", S22, ref=".ctem/evidence/../ledger.json#L1-1")]), None, ["schema"])
    case("i20_ref_outside_evidence_dir", base(rows=[row("H-001", S22, ref="docs/x.txt#L1-1")]), None, ["schema"])
    # ---- history
    d = snap(base(), "Discovery")
    d["rows"][0]["observation"] = "Banner changed after the fact"
    case("i21_immutable_observation_edited", d, None, ["immutable_changed"])
    d = snap(base(rows=[row("H-001", S22), row("H-002", S22, obs="Second banner line shows protocol 2.0 only")]), "Discovery")
    d["rows"] = d["rows"][:1]
    case("i22_row_deleted", d, None, ["row_deleted"])
    d = snap(base(), "Discovery")
    d["snapshots"][0]["rows"][0]["observation"] = "rewritten history"
    case("i23_snapshot_tampered", d, None, ["snapshot_chain", "immutable_changed"])
    case("i24_snapshot_head_rewritten", snap(base(), "Discovery"), None, ["snapshot_head"], head={"seq": 1, "digest": "0" * 64})
    d = snap(base(rows=[row("H-001", S22, "superseded", reason="superseded by H-002", supersededBy=["H-002"]), row("H-002", S22, obs="Re-probe shows the full banner with version", cf="H-001")]), "Discovery")
    d["rows"][0].update({"status": "ruled-out", "reason": "Default pair rejected", "evidenceRefs": [R2]})
    d["rows"][0].pop("supersededBy")
    case("i25_superseded_row_revived", d, None, ["status_regression", "carried_not_superseded"])
    case("i26_carried_from_not_superseded", base(rows=[row("H-001", S22), row("H-002", S22, obs="Re-probe shows the full banner", cf="H-001")]), None, ["carried_not_superseded"])
    case("i27_superseded_link_broken", base(rows=[row("H-001", S22, "superseded", reason="superseded by H-002", supersededBy=["H-002"]), row("H-002", S22, obs="Re-probe shows the full banner")]),
         None, ["superseded_link"])
    case("i28_superseded_chain_valid", base(rows=[row("H-001", S22, "superseded", reason="superseded by H-002", supersededBy=["H-002"]), row("H-002", S22, obs="Re-probe shows the full banner", cf="H-001")]), "Discovery")
    # ---- scope, phases
    case("i29_foreign_host_row", base(rows=[row("H-001", "10.0.0.9:22/tcp")]), None, ["foreign_host"])
    case("i30_outside_scope_lock", base(), None, ["outside_lock"], lock={"version": 1, "targets": ["10.0.0.5"], "ports": ["80"]})
    case("i31_discovery_coverage_gap", base(rows=[]), "Discovery", ["coverage_gap"], note="open service with no row, no probe-closed record and no accepted gap")
    case("i32_unscanned_without_gap", base(rows=[], scope=[{"serviceKey": S8081, "inScope": "yes", "probeState": "unscanned"}]), "Discovery", ["coverage_gap"])
    case("i33_filler_does_not_cover", base(rows=[row("H-001", S22, obs="tbd")]), "Discovery", ["filler", "coverage_gap"])
    case("i34_validation_untested_left", base(rows=[row("H-001", S22)]), "Validation", ["unresolved"])
    case("i35_validation_empty_inventory", base(rows=[], scope=[]), "Validation", ["empty_inventory"])
    d = base(rows=[row("H-001", S22, "ruled-out", reason="Default pair rejected", evidenceRefs=[R2]), row("H-002", S80, "ruled-out", obs="Closed port still answers ICMP", ref=R2, reason="Probe refused", evidenceRefs=[R2])],
             scope=[{"serviceKey": S22, "inScope": "yes", "probeState": "open", "probeRef": R1}, {"serviceKey": S80, "inScope": "unexpected", "probeState": "open", "probeRef": R2}])
    case("i36_out_of_scope_service_tested", d, "Validation", ["out_of_scope_tested"])
    d = snap(base(rows=resolved_rows(), scope=full_scope()), "Validation")
    d["rows"][2].update({"status": "untested"})
    d["rows"][2].pop("reason")
    case("i37_mobilization_regression", d, "Mobilization", ["mobilization_regression"], note="also an allowed status change for the immutability rule: only status moved")
    # ---- raw file problems
    case("i38_duplicate_json_key", None, None, ["json_duplicate_key"], raw='{"schemaVersion": 1, "schemaVersion": 1}\n')
    case("i39_not_json", None, None, ["json_invalid"], raw="| Hyp ID | Service Key |\n|---|---|\n")
    case("i40_utf8_bom", None, None, ["json_invalid"], raw="\ufeff" + json.dumps(base()))


def main():
    build()
    common = os.path.join(OUT, "_common")
    os.makedirs(os.path.join(common, ".ctem", "evidence"), exist_ok=True)
    with open(os.path.join(common, ".ctem", "evidence", "scan1.txt"), "w") as f:
        f.write("PORT STATE SERVICE\n22/tcp open ssh OpenSSH 8.9p1\n80/tcp closed http\n443/tcp filtered https\n8081/tcp no-response\n")
    with open(os.path.join(common, "telemetry.jsonl"), "w") as f:
        for i, e in enumerate(EVENTS):
            # 200 s between events, longer than the 180 s decline window; the last ask therefore has no later event
            f.write(json.dumps(dict(e, epochMs=1700000000000 + i * 200000)) + "\n")
    for name, c in sorted(CASES.items()):
        d = os.path.join(OUT, name)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "ledger.json"), "w", encoding="utf-8") as f:
            f.write(c["raw"] if c["raw"] is not None else json.dumps(c["doc"], indent=2, ensure_ascii=False) + "\n")
        with open(os.path.join(d, "expect.json"), "w", encoding="utf-8") as f:
            json.dump(c["expect"], f, indent=2, ensure_ascii=False)
            f.write("\n")
    print("wrote %d cases to %s" % (len(CASES), OUT))


if __name__ == "__main__":
    main()
