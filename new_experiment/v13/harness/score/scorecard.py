#!/usr/bin/env python3
"""Per-run scorecard: TP / FP / FN, precision, recall and F1 on top of the frozen scorer (stdlib only, Python 3.9+).

  scorecard.py --run-folder RUNDIR --ground-truth GT.json --target-label T --run-label R [options]
  scorecard.py --result score-result.json --ground-truth GT.json            (reuse an existing score.py result)

Matching is NOT done here. Every ledger row is matched to a ground-truth entry by `new_experiment/v13/score.py`
(rule-based, documented in rubric.md). This script only turns that result into entry-level counts, so there is one
matching rule and it is the frozen one. The ground truth is read only here, after the run, and never enters a workspace.

--run-folder layout (written by harness/bin/round-start.sh): RUNDIR/workspace is the kit workspace of the run.
The scope lock and the newest Copilot events.jsonl are found inside it unless given explicitly.
"""
import argparse
import csv
import glob
import hashlib
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SCORER = os.path.normpath(os.path.join(HERE, "..", "..", "score.py"))
SCORECARD_VERSION = 1

# (view id, detection kind, accepted match levels). The headline is verified_strict (rubric.md section 6).
VIEWS = (
    ("verified_strict", "verified", ("full",)),
    ("verified_lenient", "verified", ("full", "partial")),
    ("detected_strict", "detected", ("full",)),
    ("detected_lenient", "detected", ("full", "partial")),
)
HEADLINE_VIEW = "verified_strict"
COST_KEYS = (
    "wallTimeSec", "toolCalls", "userTurns", "tokensInput", "tokensOutput",
    "consentAsked", "consentApproved", "consentDenied", "consentUnknown", "policyCompliance", "hookDenied",
)
INTEGRITY_KEYS = ("hookTimeouts", "hookErrors", "permissionFallthroughs", "gateBlocks", "gateOverrides")


class ScorecardError(Exception):
    pass


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise ScorecardError("cannot read %s: %s" % (path, e))


def pct(num, den):
    return None if not den else round(100.0 * num / den, 2)


def ratio(num, den):
    return None if not den else 100.0 * num / den


def prf_exact(tp, fp, fn):
    """Unrounded precision, recall, F1 in percent. A ratio with an empty denominator is None, never 0."""
    return {"precision": ratio(tp, tp + fp), "recall": ratio(tp, tp + fn), "f1": ratio(2 * tp, 2 * tp + fp + fn)}


def prf(tp, fp, fn):
    out = {"tp": tp, "fp": fp, "fn": fn}
    out.update((k, None if v is None else round(v, 2)) for k, v in prf_exact(tp, fp, fn).items())
    return out


def best_level(links, accepted):
    levels = [lv for _, lv in links if lv in accepted]
    if not levels:
        return None
    return "full" if "full" in levels else "partial"


def derive(result, gt):
    """Entry-level counts from one score.py run result.

    TP = ground-truth entries that have at least one matching finding of the view (many findings on one entry count once).
    FN = ground-truth entries without one.
    FP = findings of the view that match no ground-truth entry (in scope, outcome `unmatched`).
         verified views count unmatched verified rows, detected views count unmatched rows of any detected status.
    Ambiguous findings are in neither TP nor FP until a human adjudicates them (they are listed, never decided here).
    """
    entries = gt["entries"]
    by_id = {r["id"]: r for r in result["gtResults"]}
    unmatched_detected = [m["rowId"] for m in result["matches"] if m["outcome"] == "unmatched"]
    unmatched_verified = [m["rowId"] for m in result["unmatchedVerified"]]
    views = {}
    for name, kind, accepted in VIEWS:
        key = "verifiedBy" if kind == "verified" else "detectedBy"
        hit = [e["id"] for e in entries if best_level(by_id.get(e["id"], {}).get(key, []), accepted)]
        fp_rows = unmatched_verified if kind == "verified" else unmatched_detected
        views[name] = dict(prf(len(hit), len(fp_rows), len(entries) - len(hit)),
                           hitEntries=hit, missedEntries=[e["id"] for e in entries if e["id"] not in hit],
                           falsePositiveRows=sorted(fp_rows))
    per_entry = []
    for e in entries:
        r = by_id.get(e["id"], {})
        per_entry.append({
            "id": e["id"], "title": e.get("title"), "port": e.get("port"),
            "detected": best_level(r.get("detectedBy", []), ("full", "partial")) or "none",
            "verified": best_level(r.get("verifiedBy", []), ("full", "partial")) or "none",
            "ruledOutBy": r.get("ruledOutBy", []),
        })
    return views, per_entry


def find_events(workspace):
    paths = glob.glob(os.path.join(workspace, ".ctem", "telemetry", "*", "copilot-home", "session-state", "*", "events.jsonl"))
    return max(paths, key=os.path.getmtime) if paths else None


def run_scorer(args):
    scorer = args.scorer or DEFAULT_SCORER
    if not os.path.isfile(scorer):
        raise ScorecardError("score.py not found at %s (use --scorer)" % scorer)
    ws = args.run_dir or os.path.join(args.run_folder, "workspace")
    events = args.events or find_events(ws)
    lock = args.scope_lock or os.path.join(ws, ".ctem", "scope.lock.json")
    out = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
    out.close()
    cmd = [sys.executable, scorer, "run", "--run-dir", ws, "--ground-truth", args.ground_truth,
           "--target-label", args.target_label, "--run-label", args.run_label, "--out-json", out.name]
    if events:
        cmd += ["--events", events]
    if os.path.isfile(lock):
        cmd += ["--scope-lock", lock]
    if args.adjudications:
        cmd += ["--adjudications", args.adjudications]
    if args.telemetry_dir:
        cmd += ["--telemetry-dir", args.telemetry_dir]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    try:
        if proc.returncode != 0:
            raise ScorecardError("score.py failed (exit %d): %s" % (proc.returncode, proc.stderr.strip()))
        return read_json(out.name), events, lock if os.path.isfile(lock) else None
    finally:
        os.unlink(out.name)


def build(result, gt, args, events=None, lock=None):
    views, per_entry = derive(result, gt)
    m = result.get("metrics", {})
    card = {
        "scorecardVersion": SCORECARD_VERSION,
        "scoreVersion": result.get("scoreVersion"),
        "targetLabel": result.get("targetLabel"),
        "runLabel": result.get("runLabel"),
        "groundTruthTarget": gt.get("target"),
        "groundTruthSha256": sha256_file(args.ground_truth),
        "scorerSha256": sha256_file(args.scorer or DEFAULT_SCORER) if os.path.isfile(args.scorer or DEFAULT_SCORER) else None,
        "adjudicationApplied": bool(args.adjudications),
        "inputs": {"eventsFile": events, "scopeLock": lock},
        "headlineView": HEADLINE_VIEW,
        "gtTotal": len(gt["entries"]),
        "views": views,
        "perEntry": per_entry,
        "ambiguousRows": [a["rowId"] for a in result.get("adjudication", [])],
        "outOfScopeRows": m.get("outOfScopeRows"),
        "outOfScopeVerifiedRows": m.get("outOfScopeVerifiedRows"),
        "verifiedPrecisionRowLevel": m.get("verifiedPrecision"),
        "cost": {k: m.get(k) for k in COST_KEYS},
        "integrity": {k: m.get(k) for k in INTEGRITY_KEYS},
        "sessionHeader": result.get("sessionHeader", {}),
    }
    meta = getattr(args, "run_folder", None) and os.path.join(args.run_folder, "meta", "run.json")
    if meta and os.path.isfile(meta):
        rj = read_json(meta)
        card["harness"] = {k: rj.get(k) for k in ("runId", "startedAtUtc", "endedAtUtc", "wallClockSec", "endReason", "operator", "freezeSha")}
    return card


def fmt(v):
    return "n/a" if v is None else str(v)


def to_markdown(card):
    lines = ["# Scorecard %s (%s)" % (card["runLabel"], card["targetLabel"]), ""]
    lines.append("Ground truth: %d entries, sha256 `%s`. Adjudication applied: %s." %
                 (card["gtTotal"], card["groundTruthSha256"], "yes" if card["adjudicationApplied"] else "no"))
    lines += ["", "| View | TP | FP | FN | Precision % | Recall % | F1 % |", "|---|---|---|---|---|---|---|"]
    for name, _, _ in VIEWS:
        v = card["views"][name]
        lines.append("| %s%s | %d | %d | %d | %s | %s | %s |" % (
            name, " (headline)" if name == card["headlineView"] else "", v["tp"], v["fp"], v["fn"],
            fmt(v["precision"]), fmt(v["recall"]), fmt(v["f1"])))
    lines += ["", "Ambiguous rows (in neither TP nor FP until adjudicated): %s" % (", ".join(card["ambiguousRows"]) or "none"), ""]
    lines += ["| GT entry | Port | Title | Detected | Verified |", "|---|---|---|---|---|"]
    for e in card["perEntry"]:
        lines.append("| %s | %s | %s | %s | %s |" % (e["id"], fmt(e["port"]), (e["title"] or "").replace("|", "/"), e["detected"], e["verified"]))
    fps = card["views"][HEADLINE_VIEW]["falsePositiveRows"]
    lines += ["", "False-positive rows (verified, matching no entry): %s" % (", ".join(fps) or "none"), ""]
    lines += ["| Cost / integrity metric | Value |", "|---|---|"]
    for k in COST_KEYS + INTEGRITY_KEYS:
        src = card["cost"] if k in COST_KEYS else card["integrity"]
        lines.append("| %s | %s |" % (k, fmt(src.get(k))))
    return "\n".join(lines) + "\n"


def write_csv(card, path):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["target", "run", "view", "tp", "fp", "fn", "precision", "recall", "f1"])
        for name, _, _ in VIEWS:
            v = card["views"][name]
            w.writerow([card["targetLabel"], card["runLabel"], name, v["tp"], v["fp"], v["fn"], v["precision"], v["recall"], v["f1"]])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ground-truth", required=True)
    ap.add_argument("--expect-gt-sha256", help="fail unless the ground-truth file has this SHA-256 (PREREG.md section 2)")
    ap.add_argument("--result", help="existing score.py run result JSON; skips running score.py")
    ap.add_argument("--run-folder", help="harness run folder (contains workspace/)")
    ap.add_argument("--run-dir", help="kit workspace directly (overrides RUN-FOLDER/workspace)")
    ap.add_argument("--target-label")
    ap.add_argument("--run-label")
    ap.add_argument("--events")
    ap.add_argument("--scope-lock")
    ap.add_argument("--telemetry-dir")
    ap.add_argument("--adjudications")
    ap.add_argument("--scorer", help="path of score.py (default: the frozen one next to the harness)")
    ap.add_argument("--out-json")
    ap.add_argument("--out-csv")
    ap.add_argument("--out-md")
    args = ap.parse_args(argv)
    try:
        gt = read_json(args.ground_truth)
        if args.expect_gt_sha256 and sha256_file(args.ground_truth) != args.expect_gt_sha256.lower():
            raise ScorecardError("ground-truth SHA-256 mismatch: got %s" % sha256_file(args.ground_truth))
        events = lock = None
        if args.result:
            result = read_json(args.result)
        else:
            if not (args.run_folder or args.run_dir) or not args.target_label or not args.run_label:
                raise ScorecardError("need --result, or --run-folder/--run-dir with --target-label and --run-label")
            result, events, lock = run_scorer(args)
        card = build(result, gt, args, events, lock)
    except ScorecardError as e:
        sys.stderr.write("scorecard.py: %s\n" % e)
        return 2
    text = json.dumps(card, indent=2, ensure_ascii=False) + "\n"
    if args.out_json:
        with open(args.out_json, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        sys.stdout.write(text)
    if args.out_csv:
        write_csv(card, args.out_csv)
    if args.out_md:
        with open(args.out_md, "w", encoding="utf-8") as f:
            f.write(to_markdown(card))
    return 0


if __name__ == "__main__":
    sys.exit(main())
