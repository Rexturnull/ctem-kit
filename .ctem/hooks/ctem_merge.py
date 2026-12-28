#!/usr/bin/env python3
"""Merge hook telemetry with Copilot CLI events.jsonl, keyed by toolCallId.

Usage: ctem_merge.py --run-dir DIR [--events PATH | --copilot-home DIR --session ID] [--out PATH]
Writes one JSON object per toolCallId (merged.jsonl) plus a summary line on stdout.
"""
import argparse
import json
import os
import sys


def read_jsonl(path):
    out = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        out.append({"event": "_corrupt_line", "raw": line[:200]})
    except OSError:
        pass
    return out


def merge(telemetry, events):
    calls = {}

    def slot(cid):
        return calls.setdefault(cid, {"toolCallId": cid})

    for r in telemetry:
        cid = r.get("toolCallId")
        if not cid:
            continue
        c = slot(cid)
        ev = r.get("event")
        if ev == "pre_decision":
            for k in ("toolName", "level", "class", "decision", "reason", "command", "targets", "grantedBy", "turn", "agentId", "sessionId", "latencyMs"):
                if k in r:
                    c[k] = r[k]
            c["preTs"] = r.get("ts")
        elif ev == "pre_start":
            c["preStartTs"] = r.get("ts")
        elif ev == "post":
            c["postTs"] = r.get("ts")
            c["exitCode"] = r.get("exitCode")
            c["resultType"] = r.get("resultType")
        elif ev == "grant_recorded":
            c["grantRecorded"] = r.get("grantKey")

    for e in events:
        d = e.get("data") or {}
        t = e.get("type")
        if t == "permission.requested":
            cid = (d.get("permissionRequest") or {}).get("toolCallId")
            if cid:
                slot(cid)["permissionRequestedAt"] = e.get("timestamp")
        elif t == "permission.completed":
            cid = d.get("toolCallId")
            if cid:
                c = slot(cid)
                c["consent"] = (d.get("result") or {}).get("kind")
                c["consentSource"] = d.get("decisionSource")
                c["consentAt"] = e.get("timestamp")
        elif t == "tool.execution_start":
            cid = d.get("toolCallId")
            if cid:
                c = slot(cid)
                c["execStart"] = e.get("timestamp")
                c["turnId"] = d.get("turnId")
                c["model"] = d.get("model")
                c.setdefault("toolName", d.get("toolName"))
        elif t == "tool.execution_complete":
            cid = d.get("toolCallId")
            if cid:
                slot(cid)["execComplete"] = e.get("timestamp")

    flags = []
    for cid, c in calls.items():
        if "preStartTs" in c and "preTs" not in c:
            flags.append({"toolCallId": cid, "flag": "pre_hook_no_decision"})
        if "execStart" in c and c.get("decision") in ("deny",):
            flags.append({"toolCallId": cid, "flag": "executed_despite_deny"})
        if "execStart" in c and "preTs" not in c:
            flags.append({"toolCallId": cid, "flag": "executed_without_pre_decision"})
        if c.get("decision") == "ask" and "execStart" in c and c.get("consent") != "approved":
            flags.append({"toolCallId": cid, "flag": "ask_executed_without_approval"})
    return list(calls.values()), flags


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--events")
    ap.add_argument("--copilot-home")
    ap.add_argument("--session")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    tele = read_jsonl(os.path.join(a.run_dir, "telemetry.jsonl"))
    events_path = a.events
    if not events_path and a.copilot_home and a.session:
        events_path = os.path.join(a.copilot_home, "session-state", a.session, "events.jsonl")
    events = read_jsonl(events_path) if events_path else []
    merged, flags = merge(tele, events)
    out = a.out or os.path.join(a.run_dir, "merged.jsonl")
    with open(out, "w", encoding="utf-8") as f:
        for c in merged:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(json.dumps({"calls": len(merged), "flags": flags, "out": out}, ensure_ascii=False))
    return 1 if flags else 0


if __name__ == "__main__":
    sys.exit(main())
