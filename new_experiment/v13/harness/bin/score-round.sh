#!/usr/bin/env bash
# Score one archived round: frozen score.py -> scorecard (TP/FP/FN, precision, recall, F1) as JSON, CSV and Markdown.
#
#   bin/score-round.sh <run-id> [--adjudications FILE]
#
# Needs CTEM_GT_FILE (ground-truth JSON; its SHA-256 must equal CTEM_GT_SHA256, PREREG.md section 2). Run only after all counted
# runs are archived (PREREG.md section 8). Output goes to <run>/scores/ as scorecard-pre.* (no adjudication) or scorecard-post.*
# (with --adjudications). Existing outputs are not overwritten. Runs on any machine that has the archived run folder.
set -euo pipefail

HARNESS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../lib/common.sh
. "$HARNESS_DIR/lib/common.sh"
load_config

RUN_ID="${1:-}"
require_run_id "$RUN_ID"
shift
ADJ=""
while [ $# -gt 0 ]; do
  case "$1" in
    --adjudications) ADJ="${2:?}"; shift ;;
    *) die "unknown argument: $1" ;;
  esac
  shift
done
[ -n "${CTEM_GT_FILE:-}" ] || die "CTEM_GT_FILE is not set (path of the ground-truth JSON)"
[ -f "$CTEM_GT_FILE" ] || die "ground-truth file not found: $CTEM_GT_FILE"

RUN_DIR="$(run_dir_for "$RUN_ID")"
[ -e "$RUN_DIR/MANIFEST.sha256" ] || die "$RUN_ID is not archived yet (no MANIFEST.sha256)"
STEM=scorecard-pre
ARGS=()
if [ -n "$ADJ" ]; then STEM=scorecard-post; ARGS+=(--adjudications "$ADJ"); fi
mkdir -p "$RUN_DIR/scores"
[ ! -e "$RUN_DIR/scores/$STEM.json" ] || die "$RUN_DIR/scores/$STEM.json exists; outputs are never overwritten"

python3 "$HARNESS_DIR/score/scorecard.py" --run-folder "$RUN_DIR" --ground-truth "$CTEM_GT_FILE" --expect-gt-sha256 "$CTEM_GT_SHA256" \
  --target-label "$CTEM_TARGET_LABEL" --run-label "$RUN_ID" \
  --out-json "$RUN_DIR/scores/$STEM.json" --out-csv "$RUN_DIR/scores/$STEM.csv" --out-md "$RUN_DIR/scores/$STEM.md" \
  ${ARGS[@]+"${ARGS[@]}"}
info "wrote $RUN_DIR/scores/$STEM.{json,csv,md}"
