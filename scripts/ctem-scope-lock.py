#!/usr/bin/env python3
"""Operator tool: write .ctem/scope.lock.json from the targets confirmed during Scoping.

The agent cannot run this script or write the lock (both are blocked by the hooks).
Example: scripts/ctem-scope-lock.py --target 192.0.2.0/28 --target lab.example.test --ports 22,80,8000-8100
"""
import argparse
import ipaddress
import json
import os
import re
import sys
import time

HOST_RE = re.compile(r"^(\*\.)?[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?)*$")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", action="append", required=True, help="IP, CIDR or hostname (repeatable)")
    ap.add_argument("--ports", default="*", help="comma list of ports/ranges, or * for any (default)")
    ap.add_argument("--session-id", default="")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".ctem", "scope.lock.json"))
    a = ap.parse_args()
    for t in a.target:
        try:
            ipaddress.ip_network(t, strict=False)
        except ValueError:
            if not HOST_RE.match(t):
                sys.exit("invalid target: %s" % t)
    ports = "*" if a.ports == "*" else [p.strip() for p in a.ports.split(",") if p.strip()]
    if ports != "*":
        for p in ports:
            if not re.match(r"^\d{1,5}(-\d{1,5})?$", p):
                sys.exit("invalid port spec: %s" % p)
    data = {"version": 1, "session_id": a.session_id, "locked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "targets": a.target, "ports": ports}
    out = os.path.abspath(a.out)
    if os.path.exists(out) and not os.access(out, os.W_OK):
        os.chmod(out, 0o644)
    with open(out, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    print("wrote %s" % out)


if __name__ == "__main__":
    main()
