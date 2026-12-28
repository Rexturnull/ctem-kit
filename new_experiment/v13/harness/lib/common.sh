# shellcheck shell=bash
# Shared helpers for the harness scripts. Source it after setting HARNESS_DIR.
# Nothing in the harness approves, answers or bypasses a consent prompt of the CTEM hooks. The only text it ever
# sends to the agent pane is the fixed initial prompt (send-initial-prompt.sh), once, before the agent has done anything.

if [ -z "${HARNESS_DIR:-}" ]; then
  echo "common.sh: HARNESS_DIR must be set before sourcing" >&2
  return 1
fi

# The kit checkout that contains this harness: new_experiment/v13/harness -> repository root.
KIT_DIR="${CTEM_KIT_DIR:-$(cd "$HARNESS_DIR/../../.." && pwd)}"
export KIT_DIR

die() { echo "ERROR: $*" >&2; exit 1; }
warn() { echo "WARN: $*" >&2; }
info() { echo "$*" >&2; }

utc_now() { date -u +%Y-%m-%dT%H:%M:%SZ; }
utc_stamp() { date -u +%Y%m%dT%H%M%SZ; }
epoch_now() { date -u +%s; }

load_config() {
  local cfg="${CTEM_HARNESS_CONFIG:-$HARNESS_DIR/config/experiment.env}"
  [ -f "$cfg" ] || die "config file not found: $cfg"
  # shellcheck source=/dev/null
  . "$cfg"
}

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "required command not found: $1 (see README, run kali/prepare-env.sh)"
}

# Run ids: pilot-0 (not counted), run-1 .. run-N, and a replacement slot suffix b (PREREG.md section 8 item 6).
valid_run_id() { [[ "$1" =~ ^(pilot-0|run-[1-9][0-9]*b?)$ ]]; }
is_counted_run() { [[ "$1" =~ ^run- ]]; }
run_dir_for() { echo "$CTEM_RUNS_ROOT/$1"; }
session_name_for() { echo "ctem-$1"; }

require_run_id() {
  [ -n "${1:-}" ] || die "run id required (pilot-0, run-1, run-2, run-3)"
  valid_run_id "$1" || die "invalid run id '$1' (allowed: pilot-0, run-1, run-2, run-3, or a replacement like run-2b)"
}

valid_ipv4() {
  local ip="$1" o
  [[ "$ip" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] || return 1
  local IFS=.
  for o in $ip; do [ "$((10#$o))" -le 255 ] || return 1; done
}

# Comma list of single ports only (the experiment scope has no ranges).
valid_port_list() { [[ "$1" =~ ^[0-9]{1,5}(,[0-9]{1,5})*$ ]]; }

require_target() {
  [ -n "${CTEM_TARGET_HOST:-}" ] || die "CTEM_TARGET_HOST is not set (the lab IP of the target)"
  valid_ipv4 "$CTEM_TARGET_HOST" || die "CTEM_TARGET_HOST must be an IPv4 literal, got '$CTEM_TARGET_HOST'"
  valid_port_list "$CTEM_SCOPE_PORTS" || die "CTEM_SCOPE_PORTS must be a comma list of ports, got '$CTEM_SCOPE_PORTS'"
}

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

# json_set FILE KEY JSON_VALUE: set one top-level key of a JSON object file (creates the file if missing).
json_set() {
  python3 - "$1" "$2" "$3" <<'PY'
import json, os, sys
path, key, value = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
doc = {}
if os.path.exists(path):
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
doc[key] = value
with open(path, "w", encoding="utf-8") as f:
    json.dump(doc, f, indent=2, ensure_ascii=False)
    f.write("\n")
PY
}

json_str() { python3 -c 'import json,sys; print(json.dumps(sys.argv[1]))' "$1"; }

# json_get FILE KEY: print a top-level value (empty when missing).
json_get() {
  python3 - "$1" "$2" <<'PY'
import json, sys
try:
    with open(sys.argv[1], encoding="utf-8") as f:
        v = json.load(f).get(sys.argv[2])
except (OSError, ValueError):
    v = None
print("" if v is None else v)
PY
}

file_mtime() { python3 -c 'import os,sys; print(int(os.path.getmtime(sys.argv[1])))' "$1"; }

# Newest hook telemetry file of a workspace (empty output when none).
newest_telemetry() {
  local ws="$1" d
  # shellcheck disable=SC2012
  d="$(ls -1dt "$ws"/.ctem/telemetry/*/ 2>/dev/null | head -n 1 || true)"
  if [ -n "$d" ] && [ -f "${d}telemetry.jsonl" ]; then echo "${d}telemetry.jsonl"; fi
}
