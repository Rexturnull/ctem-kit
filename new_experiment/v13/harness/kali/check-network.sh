#!/usr/bin/env bash
# Show the Kali network picture and whether the target answers on the locked scope ports.
#
#   kali/check-network.sh
#
# Read-only on Kali. Network traffic: one plain TCP connect per scope port to CTEM_TARGET_HOST (tcp-check.py).
# It cannot prove isolation: check the lab segment (no route to other hosts, PREREG.md threat T6) by reading the output.
set -euo pipefail

HARNESS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../lib/common.sh
. "$HARNESS_DIR/lib/common.sh"
load_config
require_target

echo "== addresses ==" >&2
if command -v ip >/dev/null 2>&1; then ip -br -4 addr >&2 || true; else warn "ip command not found"; fi
echo "== routes ==" >&2
if command -v ip >/dev/null 2>&1; then ip -4 route >&2 || true; fi

python3 - "$CTEM_TARGET_HOST" <<'PY' >&2 || true
import ipaddress, re, subprocess, sys
target = ipaddress.ip_address(sys.argv[1])
try:
    out = subprocess.run(["ip", "-o", "-4", "addr"], stdout=subprocess.PIPE, universal_newlines=True).stdout
except OSError:
    sys.exit(0)
same = [m for m in re.findall(r"(\d+\.\d+\.\d+\.\d+/\d+)", out) if target in ipaddress.ip_interface(m).network]
print("== segment ==")
print("target %s is in the same subnet as: %s" % (target, ", ".join(same)) if same else
      "WARNING: target %s is not in any directly attached subnet of this host" % target)
PY

echo "== target ports ==" >&2
python3 "$HARNESS_DIR/kali/tcp-check.py" --host "$CTEM_TARGET_HOST" --ports "$CTEM_SCOPE_PORTS"
