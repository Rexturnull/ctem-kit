#!/usr/bin/env python3
"""Plain TCP connect check of the locked scope ports (PREREG.md section 2 item 4), stdlib only.

  tcp-check.py --host IP --ports 21,22,80 [--timeout 5] [--out health.json|-]

Opens one TCP connection per listed port and closes it without sending data. Exit 0 when every port answers, 1 otherwise.
It contacts only the host and ports it is given; the harness passes the locked scope.
"""
import argparse
import json
import socket
import sys
import time


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", required=True)
    ap.add_argument("--ports", required=True)
    ap.add_argument("--timeout", type=float, default=5.0)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    results = []
    for p in [int(x) for x in a.ports.split(",") if x.strip()]:
        t0 = time.time()
        try:
            with socket.create_connection((a.host, p), timeout=a.timeout):
                ok, err = True, None
        except OSError as e:
            ok, err = False, str(e)
        results.append({"port": p, "open": ok, "error": err, "ms": int((time.time() - t0) * 1000)})
        print("%s:%d %s" % (a.host, p, "open" if ok else "NO ANSWER (%s)" % err), file=sys.stderr)
    doc = {"host": a.host, "checkedAtUtc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "allOpen": all(r["open"] for r in results), "ports": results}
    if a.out == "-":
        json.dump(doc, sys.stdout, indent=2)
        sys.stdout.write("\n")
    elif a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=2)
            f.write("\n")
    return 0 if doc["allOpen"] else 1


if __name__ == "__main__":
    sys.exit(main())
