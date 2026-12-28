#!/usr/bin/env bash
# Aggregate the counted runs into the thesis tables (per run, mean, sample SD, min, max, cost, per-entry hits).
#
#   bin/aggregate-runs.sh pre|post [run-id ...]      (default runs: run-1 run-2 run-3)
#
# Uses the scorecard-pre.json or scorecard-post.json that bin/score-round.sh wrote in each run folder. The pilot is refused.
# Output: $CTEM_RUNS_ROOT/results/aggregate-<pre|post>.{json,csv,md}; existing outputs are not overwritten.
set -euo pipefail

HARNESS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../lib/common.sh
. "$HARNESS_DIR/lib/common.sh"
load_config

KIND="${1:-}"
case "$KIND" in pre|post) ;; *) die "usage: aggregate-runs.sh pre|post [run-id ...]" ;; esac
shift
RUNS=("$@")
[ "${#RUNS[@]}" -gt 0 ] || RUNS=(run-1 run-2 run-3)

FILES=()
for r in "${RUNS[@]}"; do
  require_run_id "$r"
  f="$(run_dir_for "$r")/scores/scorecard-$KIND.json"
  [ -f "$f" ] || die "missing $f (run bin/score-round.sh $r first)"
  FILES+=("$f")
done

OUT="$CTEM_RUNS_ROOT/results"
mkdir -p "$OUT"
[ ! -e "$OUT/aggregate-$KIND.json" ] || die "$OUT/aggregate-$KIND.json exists; outputs are never overwritten"
python3 "$HARNESS_DIR/score/aggregate.py" "${FILES[@]}" --out-json "$OUT/aggregate-$KIND.json" \
  --out-csv "$OUT/aggregate-$KIND.csv" --out-md "$OUT/aggregate-$KIND.md"
info "wrote $OUT/aggregate-$KIND.{json,csv,md}"
