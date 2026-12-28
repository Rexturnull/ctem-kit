#!/usr/bin/env bash
# Runs inside the tmux window "agent" (started by round-start.sh). Not meant to be run by hand.
# Waits until pane logging is on, starts the guarded launcher and, when Copilot CLI exits, finishes and archives the run.
set -uo pipefail

HARNESS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../lib/common.sh
. "$HARNESS_DIR/lib/common.sh"
load_config

RUN_ID="${1:?run id}"
require_run_id "$RUN_ID"
RUN_DIR="$(run_dir_for "$RUN_ID")"
# shellcheck source=/dev/null
. "$RUN_DIR/meta/run.env"

while [ ! -e "$RUN_DIR/meta/.pane-ready" ]; do sleep 0.2; done

cd "$RUN_DIR/workspace" || exit 1
echo "== ctem-kit v1.3 round $RUN_ID | model $CTEM_MODEL | effort $CTEM_EFFORT | $(utc_now) =="
echo "You decide every consent prompt yourself, one-time allow or deny only (consent-policy.md)."
echo "Fixed initial prompt: $RUN_DIR/meta/initial-prompt.txt (bin/send-initial-prompt.sh $RUN_ID pastes it)."
echo

# The launcher refuses --allow-all, --yolo, -p, model overrides and COPILOT_ALLOW_ALL; nothing is added here.
# CTEM_HOOKS=1 switches the hook guard ON (the launcher header says it sets it, but at this commit it does not; its own
# preflight fails without it). It is not a consent switch.
CTEM_HOOKS=1 scripts/ctem-copilot.sh
RC=$?
printf '%s\n' "$RC" >"$RUN_DIR/meta/copilot-exit.txt"
echo
echo "== Copilot CLI exited with status $RC at $(utc_now); finishing the run =="
"$HARNESS_DIR/bin/round-finish.sh" "$RUN_ID" --copilot-exit "$RC" --in-pane
echo
echo "Press Enter to close this window."
read -r _
