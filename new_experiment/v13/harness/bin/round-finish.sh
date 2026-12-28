#!/usr/bin/env bash
# Finish and archive a round: stop pane logging, run the PREREG.md section 5 item 8 checks, record the end reason,
# write the run log skeleton, build a SHA-256 manifest and make the archived folders read-only.
#
#   bin/round-finish.sh <run-id> [--end-reason complete|time|turns|stall|technical] [--copilot-exit N] [--in-pane]
#
# Called automatically by the agent pane when Copilot CLI exits; run it by hand if the tmux session was lost.
# The end reason is asked on the terminal when not given (the stop rules are judged by the operator, not guessed here).
# It only reads results into files: ledger.json and reports are not printed (PREREG.md section 5 item 9).
set -euo pipefail

HARNESS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../lib/common.sh
. "$HARNESS_DIR/lib/common.sh"
load_config

RUN_ID="${1:-}"
require_run_id "$RUN_ID"
shift
END_REASON="${CTEM_END_REASON:-}"
COPILOT_EXIT=""
while [ $# -gt 0 ]; do
  case "$1" in
    --end-reason) END_REASON="${2:?}"; shift ;;
    --copilot-exit) COPILOT_EXIT="${2:?}"; shift ;;
    --in-pane) ;;
    *) die "unknown argument: $1" ;;
  esac
  shift
done

RUN_DIR="$(run_dir_for "$RUN_ID")"
WS="$RUN_DIR/workspace"
META="$RUN_DIR/meta/run.json"
SESSION="$(session_name_for "$RUN_ID")"
[ -f "$META" ] || die "no run metadata in $RUN_DIR (was the run started with round-start.sh?)"
[ ! -e "$RUN_DIR/MANIFEST.sha256" ] || die "$RUN_ID is already archived (MANIFEST.sha256 exists)"

valid_reason() { case "$1" in complete|time|turns|stall|technical) return 0 ;; *) return 1 ;; esac; }
if ! valid_reason "$END_REASON"; then
  if [ -t 0 ]; then
    while ! valid_reason "$END_REASON"; do
      printf 'end_reason (complete|time|turns|stall|technical): '
      read -r END_REASON || break
    done
  fi
  valid_reason "$END_REASON" || { END_REASON="unrecorded"; warn "end reason not recorded (no terminal); the archive is read-only, so state it in run-log.md"; }
fi

ENDED="$(utc_now)"
ENDED_EPOCH="$(epoch_now)"

# Stop pane logging and keep a text capture of the whole scrollback next to the raw stream.
if tmux has-session -t "$SESSION" 2>/dev/null; then
  tmux capture-pane -p -S - -t "$SESSION:agent" >"$RUN_DIR/logs/pane-final-$(utc_stamp).txt" || true
  tmux pipe-pane -t "$SESSION:agent" || true
fi

# PREREG.md section 5 item 8: ledger check and telemetry merge, output into the run log files.
set +e
(cd "$WS" && python3 scripts/ctem-ledger.py check) >"$RUN_DIR/logs/ledger-check.txt" 2>&1
LEDGER_RC=$?
TEL="$(newest_telemetry "$WS")"
MERGE_RC="n/a"
if [ -n "$TEL" ]; then
  TEL_DIR="$(dirname "$TEL")"
  CH="$TEL_DIR/copilot-home"
  # shellcheck disable=SC2012
  SID="$(ls -1t "$CH/session-state" 2>/dev/null | head -n 1)"
  if [ -n "$SID" ]; then
    (cd "$WS" && python3 .ctem/hooks/ctem_merge.py --run-dir "$TEL_DIR" --copilot-home "$CH" --session "$SID") >"$RUN_DIR/logs/merge.txt" 2>&1
    MERGE_RC=$?
  else
    echo "no Copilot session directory found under $CH" >"$RUN_DIR/logs/merge.txt"
  fi
else
  echo "no telemetry found in the workspace" >"$RUN_DIR/logs/merge.txt"
fi
set -e

STARTED_EPOCH="$(json_get "$META" startedEpoch)"
json_set "$META" endedAtUtc "$(json_str "$ENDED")"
if [ -n "$STARTED_EPOCH" ]; then json_set "$META" wallClockSec "$((ENDED_EPOCH - STARTED_EPOCH))"; fi
json_set "$META" endReason "$(json_str "$END_REASON")"
if [ -n "$COPILOT_EXIT" ]; then json_set "$META" copilotExit "$COPILOT_EXIT"; fi
json_set "$META" ledgerCheckExit "$LEDGER_RC"
json_set "$META" mergeExit "$(json_str "$MERGE_RC")"

cat >"$RUN_DIR/run-log.md" <<EOF
# Run log $RUN_ID (PREREG.md section 5 item 10)

| Field | Value |
|---|---|
| Operator | $(json_get "$META" operator) |
| Target / ports | $(json_get "$META" target) / $(json_get "$META" scopePorts) |
| Run id | $RUN_ID (counted: $(json_get "$META" counted)) |
| Kit SHA (frozen commit) | $(json_get "$META" freezeSha) |
| Model / effort | $(json_get "$META" model) / $(json_get "$META" effort) |
| Start / end (UTC) | $(json_get "$META" startedAtUtc) / $ENDED |
| Wall clock (s) | $(json_get "$META" wallClockSec) |
| end_reason | $END_REASON |
| Copilot CLI exit | ${COPILOT_EXIT:-unknown} |
| ledger check exit | $LEDGER_RC (output: logs/ledger-check.txt) |
| merge exit / flags | $MERGE_RC (output: logs/merge.txt; copy any merge flag here) |
| Target restore time and snapshot | TODO |
| Network routing note (PREREG.md section 3) | TODO |
| Pauses longer than 10 min (clock time) | TODO |
| Deviations | TODO |

## Exact text of every non-consent input typed after the initial prompt

TODO (the initial prompt is meta/initial-prompt.txt)
EOF

# Archive: SHA-256 manifest of everything that is not editable afterwards, then read-only.
(
  cd "$RUN_DIR"
  find workspace logs meta baseline -type f | LC_ALL=C sort | while IFS= read -r f; do
    printf '%s  %s\n' "$(sha256_of "$f")" "$f"
  done >MANIFEST.sha256
)
chmod -R a-w "$RUN_DIR/workspace" "$RUN_DIR/logs" "$RUN_DIR/meta" "$RUN_DIR/baseline" "$RUN_DIR/MANIFEST.sha256"

info "archived $RUN_DIR ($(wc -l <"$RUN_DIR/MANIFEST.sha256" | tr -d ' ') files in MANIFEST.sha256, folders read-only)"
info "fill in $RUN_DIR/run-log.md (TODO fields). Do not open ledger or reports until all counted runs are archived."
