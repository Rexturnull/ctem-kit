#!/usr/bin/env bash
# Entry used by .github/hooks/ctem.json so the same hooks run under Copilot CLI and VS Code (Copilot harness).
#   run_hook.sh <pre|perm|post|postfail|prompt|stop|start|end|substart|substop|notify>
# VS Code starts hooks from a GUI process with a minimal PATH and without the launcher's environment, so this wrapper:
#   - finds python3 itself (Homebrew, /usr/local, /usr/bin and pyenv shims included),
#   - pins CTEM_REPO_ROOT to the repo this script lives in,
#   - turns the guard on by default (CTEM_HOOKS=1); set CTEM_HOOKS=0 only to switch the guard off on purpose.
# No Python means no policy: decision events then fail closed (exit 2) instead of silently allowing.
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export CTEM_REPO_ROOT="${CTEM_REPO_ROOT:-$(cd "$HERE/../.." && pwd)}"
export CTEM_HOOKS="${CTEM_HOOKS:-1}"
EVENT="${1:-}"

PY=""
for cand in python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3 "$HOME/.pyenv/shims/python3"; do
  if command -v "$cand" >/dev/null 2>&1 && "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
    PY="$cand"
    break
  fi
done

if [ -z "$PY" ]; then
  [ "$CTEM_HOOKS" = "0" ] && exit 0
  echo "CTEM guard: python3 >= 3.9 not found on PATH; install it or start VS Code from a shell that has it" >&2
  case "$EVENT" in
    pre) printf '%s\n' '{"permissionDecision":"deny","permissionDecisionReason":"CTEM guard: python3 >= 3.9 is not available to the hook, so this call cannot be reviewed."}' ; exit 2 ;;
    perm) printf '%s\n' '{"behavior":"deny","message":"CTEM guard: python3 >= 3.9 is not available to the hook."}'; exit 2 ;;
  esac
  exit 1
fi

exec "$PY" "$HERE/ctem_hook.py" "$@"
