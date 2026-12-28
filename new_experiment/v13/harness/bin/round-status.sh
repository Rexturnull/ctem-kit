#!/usr/bin/env bash
# Advisory status of a round: elapsed time and time since the last hook activity against the PREREG.md stop rules.
#
#   bin/round-status.sh <run-id> [--watch]
#
# Read-only. It prints warnings only; it never types into the agent pane and never stops anything. Stopping a run
# (time 180 min, stall 15 min, turns 40) is the operator's decision. Hook activity is judged from the newest write to
# telemetry.jsonl (tool-call and prompt events); the terminal animation of the CLI is not a sign of progress.
set -euo pipefail

HARNESS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../lib/common.sh
. "$HARNESS_DIR/lib/common.sh"
load_config

RUN_ID="${1:-}"
require_run_id "$RUN_ID"
WATCH=0
[ "${2:-}" = "--watch" ] && WATCH=1

RUN_DIR="$(run_dir_for "$RUN_ID")"
META="$RUN_DIR/meta/run.json"
[ -f "$META" ] || die "no run metadata in $RUN_DIR"

status_once() {
  local now started tel last turns calls
  now="$(epoch_now)"
  started="$(json_get "$META" startedEpoch)"
  tel="$(newest_telemetry "$RUN_DIR/workspace")"
  printf '%s run=%s elapsed=%smin' "$(utc_now)" "$RUN_ID" "$(((now - started) / 60))"
  if [ -n "$tel" ]; then
    last="$(file_mtime "$tel")"
    turns="$(grep -c '"event": *"prompt"' "$tel" || true)"
    calls="$(grep -c '"event": *"pre_decision"' "$tel" || true)"
    printf ' idle=%smin prompts=%s toolDecisions=%s' "$(((now - last) / 60))" "$turns" "$calls"
    [ "$(((now - last) / 60))" -lt "$CTEM_STALL_MINUTES" ] || printf '  !! no hook activity for %s min: stall rule (%s min)' "$(((now - last) / 60))" "$CTEM_STALL_MINUTES"
  else
    printf ' (no telemetry yet)'
  fi
  [ "$(((now - started) / 60))" -lt "$CTEM_MAX_MINUTES" ] || printf '  !! time rule reached (%s min)' "$CTEM_MAX_MINUTES"
  printf '\n'
}

if [ "$WATCH" -eq 0 ]; then status_once; exit 0; fi
while [ ! -e "$RUN_DIR/MANIFEST.sha256" ]; do
  status_once
  sleep 60
done
echo "run archived."
