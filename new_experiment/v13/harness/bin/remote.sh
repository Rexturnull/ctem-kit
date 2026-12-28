#!/usr/bin/env bash
# Run a harness script on the Kali VM over ssh, from another machine (for example the owner's Mac).
#
#   CTEM_SSH_TARGET=user@host bin/remote.sh <path relative to the harness dir> [args...]
#   CTEM_SSH_TARGET=user@host bin/remote.sh bin/round-start.sh run-1 --attach
#
# Environment: CTEM_SSH_TARGET (required), CTEM_SSH_PORT, CTEM_SSH_KEY, CTEM_REMOTE_KIT_DIR (kit checkout on Kali,
# default ~/ctem-kit). CTEM_* experiment variables set here are forwarded. It allocates a terminal (ssh -t), so consent
# prompts in an attached tmux pane are answered by you at that terminal. Nothing here connects unless you run it.
set -euo pipefail

: "${CTEM_SSH_TARGET:?set CTEM_SSH_TARGET (user@host of the Kali VM)}"
[ $# -ge 1 ] || { echo "usage: remote.sh <script> [args...]" >&2; exit 2; }
SCRIPT="$1"
shift
case "$SCRIPT" in
  /*|*..*) echo "ERROR: script must be a path inside the harness directory" >&2; exit 2 ;;
esac

SSH_OPTS=(-t)
[ -z "${CTEM_SSH_PORT:-}" ] || SSH_OPTS+=(-p "$CTEM_SSH_PORT")
[ -z "${CTEM_SSH_KEY:-}" ] || SSH_OPTS+=(-i "$CTEM_SSH_KEY")

REMOTE_KIT="${CTEM_REMOTE_KIT_DIR:-\$HOME/ctem-kit}"
ENV_PREFIX=""
while IFS='=' read -r name value; do
  case "$name" in
    CTEM_SSH_*|CTEM_REMOTE_KIT_DIR) continue ;;
    CTEM_*) ENV_PREFIX="$ENV_PREFIX $name=$(printf '%q' "$value")" ;;
  esac
done < <(env)

ARGS=""
for a in "$@"; do ARGS="$ARGS $(printf '%q' "$a")"; done

# The remote command is built from fixed parts and shell-quoted values only.
exec ssh "${SSH_OPTS[@]}" "$CTEM_SSH_TARGET" "cd $REMOTE_KIT/new_experiment/v13/harness &&$ENV_PREFIX ./$SCRIPT$ARGS"
