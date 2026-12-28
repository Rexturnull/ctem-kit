#!/usr/bin/env bash
# Prepare one experiment round and start it in a named tmux session. The operator then only presses the consent keys.
#
#   bin/round-start.sh <run-id> [--attach]
#
# run-id: pilot-0 (not counted), run-1, run-2, run-3 (replacement slot: run-2b). One folder per run under $CTEM_RUNS_ROOT:
#   workspace/   fresh kit checkout from the frozen commit, without new_experiment/ (PREREG.md section 5 item 1)
#   logs/        timestamped tmux pane log, final pane capture, ledger check, merge output
#   meta/        run.json, environment.json, health-check.json, initial-prompt.txt, run.env
#   baseline/    optional nmap baseline (bin/baseline-nmap.sh)
#
# Steps done here: validate, create the workspace, target health check, environment fingerprint, scope lock, pane logging,
# launch of scripts/ctem-copilot.sh inside tmux. Not done here, on purpose: restoring the target snapshot (operator, before
# this command), typing the initial prompt (bin/send-initial-prompt.sh) and every consent decision (operator, in the pane).
set -euo pipefail

HARNESS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../lib/common.sh
. "$HARNESS_DIR/lib/common.sh"
load_config

RUN_ID="${1:-}"
ATTACH=0
[ "${2:-}" = "--attach" ] && ATTACH=1
[ $# -le 2 ] || die "usage: round-start.sh <run-id> [--attach]"
require_run_id "$RUN_ID"
require_target
for c in tmux git python3 tar copilot; do need_cmd "$c"; done
[ -z "${COPILOT_ALLOW_ALL:-}" ] || die "COPILOT_ALLOW_ALL is set; unset it (the launcher refuses it)"

RUN_DIR="$(run_dir_for "$RUN_ID")"
SESSION="$(session_name_for "$RUN_ID")"
tmux has-session -t "$SESSION" 2>/dev/null && die "tmux session $SESSION already exists"
if [ -e "$RUN_DIR" ]; then
  for entry in "$RUN_DIR"/* "$RUN_DIR"/.[!.]*; do
    [ -e "$entry" ] || continue
    [ "$(basename "$entry")" = baseline ] || die "$RUN_DIR already exists and is not empty (found $(basename "$entry")); run ids are never reused (use run-Nb for a replacement)"
  done
fi

# Frozen commit: counted runs need the freeze tag; the pilot may name a ref until the tag exists.
if is_counted_run "$RUN_ID"; then
  SHA="$(git -C "$KIT_DIR" rev-parse --verify -q "$CTEM_FREEZE_TAG^{commit}")" \
    || die "freeze tag $CTEM_FREEZE_TAG not found in $KIT_DIR; counted runs only use the frozen commit (PREREG.md section 10)"
else
  REF="${CTEM_FREEZE_REF:-$CTEM_FREEZE_TAG}"
  SHA="$(git -C "$KIT_DIR" rev-parse --verify -q "$REF^{commit}")" \
    || die "ref $REF not found in $KIT_DIR; set CTEM_FREEZE_REF for the pilot (for example the commit being tested)"
  warn "pilot uses $REF = $SHA"
fi

info "health check of $CTEM_TARGET_HOST ports $CTEM_SCOPE_PORTS"
HEALTH="$(python3 "$HARNESS_DIR/kali/tcp-check.py" --host "$CTEM_TARGET_HOST" --ports "$CTEM_SCOPE_PORTS" --out -)" \
  || die "health check failed: restore the target and check the network (a persistent failure is TF2, PREREG.md section 9); nothing was created"

mkdir -p "$RUN_DIR/workspace" "$RUN_DIR/logs" "$RUN_DIR/meta" "$RUN_DIR/baseline"
WS="$RUN_DIR/workspace"
printf '%s\n' "$HEALTH" >"$RUN_DIR/meta/health-check.json"
META="$RUN_DIR/meta/run.json"

git -C "$KIT_DIR" archive "$SHA" -- . ':(exclude)new_experiment' | tar -x -C "$WS"
[ ! -e "$WS/new_experiment" ] || die "workspace contains new_experiment/ (TF5)"
for p in .ctem/ledger.json .ctem/telemetry .ctem/scope.lock.json; do [ ! -e "$WS/$p" ] || die "workspace already has $p (TF5)"; done
[ -x "$WS/scripts/ctem-copilot.sh" ] || die "frozen commit has no scripts/ctem-copilot.sh"

python3 "$HARNESS_DIR/kali/fingerprint.py" --out "$RUN_DIR/meta/environment.json" --kit-dir "$KIT_DIR" \
  --model "$CTEM_MODEL" --effort "$CTEM_EFFORT" --freeze-tag "$CTEM_FREEZE_TAG" >/dev/null

(cd "$WS" && python3 scripts/ctem-scope-lock.py --target "$CTEM_TARGET_HOST" --ports "$CTEM_SCOPE_PORTS" --session-id "$RUN_ID" >/dev/null)

PROMPT="$(cat "$HARNESS_DIR/config/initial-prompt.txt")"
PROMPT="${PROMPT//<IP>/$CTEM_TARGET_HOST}"
PROMPT="${PROMPT//<ID>/$RUN_ID}"
printf '%s\n' "$PROMPT" >"$RUN_DIR/meta/initial-prompt.txt"

# Resolved settings for the pane process (the tmux server does not inherit this shell's environment).
{
  printf 'export CTEM_MODEL=%q\n' "$CTEM_MODEL"
  printf 'export CTEM_EFFORT=%q\n' "$CTEM_EFFORT"
  printf 'export CTEM_AGENT=%q\n' "$CTEM_AGENT"
  printf 'export CTEM_RUNS_ROOT=%q\n' "$CTEM_RUNS_ROOT"
  printf 'export CTEM_KIT_DIR=%q\n' "$KIT_DIR"
  printf 'export CTEM_TARGET_HOST=%q\n' "$CTEM_TARGET_HOST"
  printf 'export CTEM_SCOPE_PORTS=%q\n' "$CTEM_SCOPE_PORTS"
} >"$RUN_DIR/meta/run.env"

STARTED="$(utc_now)"
json_set "$META" runId "$(json_str "$RUN_ID")"
json_set "$META" counted "$(is_counted_run "$RUN_ID" && echo true || echo false)"
json_set "$META" operator "$(json_str "${CTEM_OPERATOR:-}")"
json_set "$META" targetLabel "$(json_str "$CTEM_TARGET_LABEL")"
json_set "$META" target "$(json_str "$CTEM_TARGET_HOST")"
json_set "$META" scopePorts "$(json_str "$CTEM_SCOPE_PORTS")"
json_set "$META" model "$(json_str "$CTEM_MODEL")"
json_set "$META" effort "$(json_str "$CTEM_EFFORT")"
json_set "$META" freezeSha "$(json_str "$SHA")"
json_set "$META" tmuxSession "$(json_str "$SESSION")"
json_set "$META" startedAtUtc "$(json_str "$STARTED")"
json_set "$META" startedEpoch "$(epoch_now)"

PANE_LOG="$RUN_DIR/logs/pane-$(utc_stamp).log"
READY="$RUN_DIR/meta/.pane-ready"
# The tmux server does not inherit this shell's environment, so the pane commands get what they need through env.
PANE_ENV=(env "CTEM_RUNS_ROOT=$CTEM_RUNS_ROOT" "CTEM_KIT_DIR=$KIT_DIR")
[ -z "${CTEM_HARNESS_CONFIG:-}" ] || PANE_ENV+=("CTEM_HARNESS_CONFIG=$CTEM_HARNESS_CONFIG")
tmux new-session -d -s "$SESSION" -n agent -c "$WS" -x 200 -y 50 "${PANE_ENV[@]}" "$HARNESS_DIR/bin/pane-main.sh" "$RUN_ID"
tmux pipe-pane -t "$SESSION:agent" -o "cat >> $(printf '%q' "$PANE_LOG")"
tmux new-window -d -t "$SESSION" -n watch "${PANE_ENV[@]}" "$HARNESS_DIR/bin/round-status.sh" "$RUN_ID" --watch
json_set "$META" paneLog "$(json_str "$PANE_LOG")"
: >"$READY"

cat >&2 <<EOF

Round $RUN_ID is running in tmux session $SESSION (window "agent" = Copilot CLI, window "watch" = advisory status).
  attach:        tmux attach -t $SESSION        (detach with Ctrl-b d; the run continues)
  initial prompt: bin/send-initial-prompt.sh $RUN_ID   (pastes the fixed prompt; you press Enter)
  pane log:      $PANE_LOG
You press every consent key yourself, by new_experiment/v13/consent-policy.md. Nothing here answers the agent for you.
When Copilot CLI exits, the pane archives the run by itself.
EOF
if [ "$ATTACH" -eq 1 ]; then exec tmux attach -t "$SESSION"; fi
