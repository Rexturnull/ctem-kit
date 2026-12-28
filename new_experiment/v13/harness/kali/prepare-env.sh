#!/usr/bin/env bash
# Check (and optionally install) what a counted run needs on the Kali VM, and record the environment fingerprint.
#
#   kali/prepare-env.sh [--install] [--install-copilot] [--check-model] [--out FILE] [--no-packages]
#
#   (default)           read-only checks + fingerprint; exit 1 when a required tool is missing
#   --install           apt-get install the missing required/optional tools (needs sudo); never used during a run
#   --install-copilot   install the pinned Copilot CLI with the official script (CTEM_COPILOT_VERSION)
#   --check-model       send one tiny prompt to the pinned model with Copilot CLI in non-interactive mode (uses one request);
#                       it is not an experiment run and runs in an empty temp directory with no tools approved
#   --out FILE          fingerprint path (default $CTEM_RUNS_ROOT/environment.json); the dpkg list is stored next to it
set -euo pipefail

HARNESS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../lib/common.sh
. "$HARNESS_DIR/lib/common.sh"
load_config

DO_INSTALL=0 DO_COPILOT=0 DO_MODEL=0 PACKAGES=1 OUT=""
while [ $# -gt 0 ]; do
  case "$1" in
    --install) DO_INSTALL=1 ;;
    --install-copilot) DO_COPILOT=1 ;;
    --check-model) DO_MODEL=1 ;;
    --no-packages) PACKAGES=0 ;;
    --out) OUT="${2:?--out needs a file}"; shift ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
  shift
done
OUT="${OUT:-$CTEM_RUNS_ROOT/environment.json}"
mkdir -p "$(dirname "$OUT")"

REQUIRED_TOOLS=(git python3 tmux nmap curl ssh)
OPTIONAL_TOOLS=(nuclei jq)
# Debian/Kali package that provides each command
pkg_for() {
  case "$1" in
    ssh) echo openssh-client ;;
    *) echo "$1" ;;
  esac
}

missing_required=()
missing_optional=()
for t in "${REQUIRED_TOOLS[@]}"; do command -v "$t" >/dev/null 2>&1 || missing_required+=("$t"); done
for t in "${OPTIONAL_TOOLS[@]}"; do command -v "$t" >/dev/null 2>&1 || missing_optional+=("$t"); done

if [ "$DO_INSTALL" -eq 1 ] && { [ "${#missing_required[@]}" -gt 0 ] || [ "${#missing_optional[@]}" -gt 0 ]; }; then
  pkgs=()
  for t in "${missing_required[@]}" "${missing_optional[@]}"; do pkgs+=("$(pkg_for "$t")"); done
  info "installing: ${pkgs[*]}"
  sudo apt-get update
  sudo apt-get install -y "${pkgs[@]}"
  missing_required=()
  missing_optional=()
  for t in "${REQUIRED_TOOLS[@]}"; do command -v "$t" >/dev/null 2>&1 || missing_required+=("$t"); done
  for t in "${OPTIONAL_TOOLS[@]}"; do command -v "$t" >/dev/null 2>&1 || missing_optional+=("$t"); done
fi

if [ "$DO_COPILOT" -eq 1 ]; then
  info "installing Copilot CLI $CTEM_COPILOT_VERSION with the official script"
  curl -fsSL https://gh.io/copilot-install | VERSION="$CTEM_COPILOT_VERSION" bash
  export PATH="$HOME/.local/bin:$PATH"
fi

problems=0
report() { printf '%-10s %s\n' "$1" "$2" >&2; }

for t in "${REQUIRED_TOOLS[@]}"; do
  if command -v "$t" >/dev/null 2>&1; then report ok "$t"; else report MISSING "$t (required)"; problems=$((problems + 1)); fi
done
for t in "${OPTIONAL_TOOLS[@]}"; do
  if command -v "$t" >/dev/null 2>&1; then report ok "$t"; else report missing "$t (optional)"; fi
done

if python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
  report ok "python3 >= 3.9"
else
  report MISSING "python3 >= 3.9"; problems=$((problems + 1))
fi

if command -v copilot >/dev/null 2>&1; then
  COPILOT_VERSION="$(copilot --version 2>/dev/null | head -n 1 || true)"
  report ok "copilot: $COPILOT_VERSION"
  if ! copilot --help 2>&1 | grep -q -- '--reasoning-effort'; then
    report MISSING "this copilot build has no --reasoning-effort flag"; problems=$((problems + 1))
  fi
  case "$COPILOT_VERSION" in
    *"${CTEM_COPILOT_VERSION#v}"*) ;;
    *) warn "copilot version '$COPILOT_VERSION' differs from the pinned $CTEM_COPILOT_VERSION (docs/kali-setup.md); record it in PREREG.md section 3 before the pilot" ;;
  esac
else
  report MISSING "copilot (run with --install-copilot, see docs/kali-setup.md)"; problems=$((problems + 1))
fi

if [ -n "${COPILOT_ALLOW_ALL:-}" ]; then
  report MISSING "COPILOT_ALLOW_ALL is set; unset it (the launcher refuses it)"; problems=$((problems + 1))
fi

# Written (overwritten) only by --check-model, next to the fingerprint; scripts here never delete files.
MODEL_JSON="$(dirname "$OUT")/model-check.json"
if [ "$DO_MODEL" -eq 1 ]; then
  if command -v copilot >/dev/null 2>&1; then
    probe_dir="$(mktemp -d "${TMPDIR:-/tmp}/ctem-model-probe.XXXXXX")"
    probe_out="$(cd "$probe_dir" && timeout 180 copilot -p "Reply with the single word OK." --model "$CTEM_MODEL" \
      --reasoning-effort "$CTEM_EFFORT" --no-auto-update 2>&1)" && probe_rc=0 || probe_rc=$?
    if [ "$probe_rc" -eq 0 ] && ! printf '%s' "$probe_out" | grep -qi 'not available\|unknown model\|invalid model'; then
      report ok "model $CTEM_MODEL (effort $CTEM_EFFORT) answered"
      model_ok=true
    else
      report MISSING "model $CTEM_MODEL did not answer (exit $probe_rc): $(printf '%s' "$probe_out" | head -n 3 | tr '\n' ' ')"
      problems=$((problems + 1)); model_ok=false
    fi
    python3 - "$MODEL_JSON" "$CTEM_MODEL" "$CTEM_EFFORT" "$model_ok" "$probe_rc" "$(printf '%s' "$probe_out" | head -c 500)" <<'PY'
import json, sys, time
path, model, effort, ok, rc, text = sys.argv[1:7]
with open(path, "w", encoding="utf-8") as f:
    json.dump({"checkedAtUtc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "model": model, "effort": effort,
               "ok": ok == "true", "exitCode": int(rc), "outputHead": text}, f, indent=2)
PY
  else
    report MISSING "cannot check the model without copilot"; problems=$((problems + 1))
  fi
else
  info "model availability not checked (use --check-model before the pilot)"
fi

EXTRA_ARGS=()
if [ "$PACKAGES" -eq 1 ]; then EXTRA_ARGS+=(--packages-out "$(dirname "$OUT")/dpkg-l.txt"); fi
if [ "$DO_MODEL" -eq 1 ] && [ -s "$MODEL_JSON" ]; then EXTRA_ARGS+=(--model-check-file "$MODEL_JSON"); fi
python3 "$HARNESS_DIR/kali/fingerprint.py" --out "$OUT" --kit-dir "$KIT_DIR" --model "$CTEM_MODEL" --effort "$CTEM_EFFORT" \
  --freeze-tag "$CTEM_FREEZE_TAG" ${EXTRA_ARGS[@]+"${EXTRA_ARGS[@]}"} >&2

if [ "$problems" -gt 0 ]; then
  echo "prepare-env: $problems problem(s); fingerprint still written to $OUT" >&2
  exit 1
fi
echo "prepare-env: ready; fingerprint at $OUT" >&2
