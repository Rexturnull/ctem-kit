#!/usr/bin/env bash
# Launch GitHub Copilot CLI for a CTEM session with the hook guardrails active.
#   scripts/ctem-copilot.sh [extra copilot args]
# Env: CTEM_MODEL (optional; default is the Copilot CLI's own default model), CTEM_EFFORT (default medium), CTEM_AGENT (optional custom agent),
#      CTEM_NO_HARDEN=1 (skip chmod a-w), CTEM_GATE_RETRIES.
# Only sessions started here are guarded (CTEM_HOOKS=1); a copilot started any other way is unguarded.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODEL="${CTEM_MODEL:-}"
EFFORT="${CTEM_EFFORT:-medium}"
HOOK="$REPO/.ctem/hooks/ctem_hook.py"

die() { echo "ctem-copilot: $*" >&2; exit 1; }

command -v copilot >/dev/null 2>&1 || die "copilot CLI not found in PATH (see docs/getting-started.md)"
command -v python3 >/dev/null 2>&1 || die "python3 not found in PATH"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || die "python3 >= 3.9 is required (found $(python3 -V 2>&1))"

# The reasoning effort must be pinned explicitly; refuse to run if it cannot be.
case "$EFFORT" in
  none|minimal|low|medium|high|xhigh|max) ;;
  *) die "CTEM_EFFORT=$EFFORT is not a valid reasoning effort (none|minimal|low|medium|high|xhigh|max)" ;;
esac
copilot --help 2>&1 | grep -q -- '--reasoning-effort' || die "this copilot build has no --reasoning-effort flag; cannot pin the effort, upgrade the CLI"
COPILOT_VERSION="$(copilot --version 2>/dev/null | head -n 1 || true)"

# The guardrails only mean something when the CLI cannot be switched to blanket approval.
if [ -n "${COPILOT_ALLOW_ALL:-}" ]; then
  die "COPILOT_ALLOW_ALL is set in your environment; unset it (it approves every tool and trusts every folder)"
fi
for a in "$@"; do
  case "$a" in
    --allow-all|--allow-all-tools|--allow-all-paths|--allow-all-urls|--yolo|--allow-tool|--allow-tool=*|-p|--prompt|--autopilot|--no-ask-user|--no-custom-instructions|--model|--model=*|--reasoning-effort|--reasoning-effort=*|--effort|--effort=*|--config-dir|--config-dir=*)
      die "argument $a is not allowed by the launcher" ;;
  esac
done

RUN_ID="$(date -u +%Y%m%dT%H%M%SZ)"
RUN_DIR="$REPO/.ctem/telemetry/$RUN_ID"
mkdir -p "$RUN_DIR/copilot-home" "$RUN_DIR/cli-logs"

# Isolated Copilot home: repo hooks load only for trusted folders, and the user's own config stays untouched.
CTEM_TRUST_DIR="$REPO" python3 -c '
import json, os, sys
home = sys.argv[1]
with open(os.path.join(home, "config.json"), "w") as f:
    json.dump({"trustedFolders": [os.environ["CTEM_TRUST_DIR"]], "effortLevel": sys.argv[3], **({"model": sys.argv[2]} if sys.argv[2] else {})}, f)
' "$RUN_DIR/copilot-home" "$MODEL" "$EFFORT"

export COPILOT_HOME="$RUN_DIR/copilot-home"
export CTEM_RUN_DIR="$RUN_DIR"
export CTEM_REPO_ROOT="$REPO"
unset COPILOT_ALLOW_ALL
# Switches the hooks on for this session only; it is a guard switch, not an approval, so every consent is still a human key.
export CTEM_HOOKS=1
# The hooks read the pinned model and effort from the environment; export the values actually used (model only when set).
if [ -n "$MODEL" ]; then export CTEM_MODEL="$MODEL"; else unset CTEM_MODEL; fi
export CTEM_EFFORT="$EFFORT"

python3 "$HOOK" --selfcheck --require-scope >"$RUN_DIR/preflight.json" || {
  cat "$RUN_DIR/preflight.json" >&2
  die "preflight failed (see above). Lock the scope first: scripts/ctem-scope-lock.py --help"
}

python3 "$HOOK" --header || die "could not write the telemetry session header"

if [ -z "${CTEM_NO_HARDEN:-}" ]; then
  # Make guard files read-only so a stray write fails even if a rule has a gap (chmod itself is denied to the agent).
  for f in "$REPO/.ctem/scope.lock.json" "$REPO/.ctem/hooks/risk_rules.json" "$REPO/.ctem/hooks/ctem_hook.py" \
           "$REPO/.ctem/hooks/ctem_hooks/"*.py "$REPO/.ctem/hooks/run_hook.sh" "$REPO/.github/hooks/ctem.json"; do
    [ -f "$f" ] && chmod a-w "$f"
  done
fi

# Backup deny list, generated from the same rules file the hook uses.
DENY_ARGS=()
while IFS= read -r rule; do
  DENY_ARGS+=("--deny-tool=$rule")
done < <(python3 -c '
import json, sys
for r in json.load(open(sys.argv[1]))["deny_tool"]:
    print(r)
' "$REPO/.ctem/hooks/risk_rules.json")

AGENT_ARGS=()
[ -n "${CTEM_AGENT:-}" ] && AGENT_ARGS=(--agent "$CTEM_AGENT")

echo "ctem-copilot: model=${MODEL:-<copilot default>} effort=$EFFORT run=$RUN_DIR" >&2
cd "$REPO"
set +e
copilot ${MODEL:+--model "$MODEL"} --reasoning-effort "$EFFORT" --no-auto-update --log-dir "$RUN_DIR/cli-logs" \
  ${AGENT_ARGS[@]+"${AGENT_ARGS[@]}"} "${DENY_ARGS[@]}" "$@"
status=$?
set -e

# Merge hook telemetry with the CLI's own permission records for the newest session.
SESSION="$(ls -t "$COPILOT_HOME/session-state" 2>/dev/null | head -1 || true)"
if [ -n "$SESSION" ]; then
  python3 "$REPO/.ctem/hooks/ctem_merge.py" --run-dir "$RUN_DIR" --copilot-home "$COPILOT_HOME" --session "$SESSION" >&2 || true
fi
exit "$status"
