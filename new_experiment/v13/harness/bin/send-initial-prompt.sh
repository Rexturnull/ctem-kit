#!/usr/bin/env bash
# Paste the fixed initial prompt (PREREG.md section 5 item 5) into the agent pane. You press Enter yourself.
#
#   bin/send-initial-prompt.sh <run-id>
#
# Only the text of meta/initial-prompt.txt is pasted (tmux bracketed paste, no Enter). Allowed once per run and only before
# the agent has done anything: it refuses when a prompt was already submitted or any tool decision exists in the telemetry,
# so it can never answer a consent prompt. There is no option to send other text or keys.
set -euo pipefail

HARNESS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../lib/common.sh
. "$HARNESS_DIR/lib/common.sh"
load_config

RUN_ID="${1:-}"
require_run_id "$RUN_ID"
[ $# -eq 1 ] || die "usage: send-initial-prompt.sh <run-id>"
need_cmd tmux

RUN_DIR="$(run_dir_for "$RUN_ID")"
SESSION="$(session_name_for "$RUN_ID")"
PROMPT_FILE="$RUN_DIR/meta/initial-prompt.txt"
SENT="$RUN_DIR/meta/.initial-prompt-pasted"
[ -f "$PROMPT_FILE" ] || die "no $PROMPT_FILE"
tmux has-session -t "$SESSION" 2>/dev/null || die "tmux session $SESSION not found"
[ ! -e "$SENT" ] || die "the initial prompt was already pasted for $RUN_ID"

TEL="$(newest_telemetry "$RUN_DIR/workspace")"
if [ -n "$TEL" ] && grep -q '"event": *"\(pre_decision\|prompt\)"' "$TEL"; then
  die "the agent session already has prompts or tool decisions; the initial prompt is only pasted before that"
fi

: >"$SENT"
tmux load-buffer -b ctem-initial-prompt "$PROMPT_FILE"
tmux paste-buffer -p -b ctem-initial-prompt -t "$SESSION:agent"
info "pasted the initial prompt into $SESSION:agent. Check it in the pane, then press Enter there yourself."
