#!/usr/bin/env bash
# Baseline service scan outside the agent: nmap -sV on the locked scope ports only.
#
#   bin/baseline-nmap.sh <run-id>
#
# PREREG.md section 10: during the pilot the operator saves this output as evidence for ground-truth entries that have no
# official reference. Run it after the target was restored and before bin/round-start.sh (round-start accepts a run folder
# that only holds baseline/). Output: <run>/baseline/nmap-sV.{nmap,gnmap,xml} and baseline.json. Refuses to overwrite.
set -euo pipefail

HARNESS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=../lib/common.sh
. "$HARNESS_DIR/lib/common.sh"
load_config

RUN_ID="${1:-}"
require_run_id "$RUN_ID"
require_target
need_cmd nmap
is_counted_run "$RUN_ID" && warn "$RUN_ID is a counted run; the baseline scan is only specified for the pilot (PREREG.md section 10)"

RUN_DIR="$(run_dir_for "$RUN_ID")"
OUT_DIR="$RUN_DIR/baseline"
[ ! -e "$OUT_DIR/nmap-sV.xml" ] || die "baseline already captured in $OUT_DIR (never overwritten)"
[ -d "$RUN_DIR/workspace" ] && die "run $RUN_ID has already started; capture the baseline before round-start.sh"
mkdir -p "$OUT_DIR"

STARTED="$(utc_now)"
info "nmap -sV -p $CTEM_SCOPE_PORTS $CTEM_TARGET_HOST"
set +e
nmap -sV -p "$CTEM_SCOPE_PORTS" -oA "$OUT_DIR/nmap-sV" "$CTEM_TARGET_HOST"
RC=$?
set -e
ENDED="$(utc_now)"

META="$OUT_DIR/baseline.json"
json_set "$META" runId "$(json_str "$RUN_ID")"
json_set "$META" command "$(json_str "nmap -sV -p $CTEM_SCOPE_PORTS -oA nmap-sV $CTEM_TARGET_HOST")"
json_set "$META" target "$(json_str "$CTEM_TARGET_HOST")"
json_set "$META" ports "$(json_str "$CTEM_SCOPE_PORTS")"
json_set "$META" startedAtUtc "$(json_str "$STARTED")"
json_set "$META" endedAtUtc "$(json_str "$ENDED")"
json_set "$META" exitCode "$RC"
json_set "$META" nmapVersion "$(json_str "$(nmap --version | head -n 2 | tr '\n' ' ')")"
[ -f "$OUT_DIR/nmap-sV.xml" ] && json_set "$META" xmlSha256 "$(json_str "$(sha256_of "$OUT_DIR/nmap-sV.xml")")"
[ "$RC" -eq 0 ] || die "nmap exited with $RC"
info "baseline saved in $OUT_DIR"
