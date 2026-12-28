#!/usr/bin/env python3
"""Aggregate the counted runs into thesis-ready tables (stdlib only, Python 3.9+).

  aggregate.py scorecard-run1.json scorecard-run2.json scorecard-run3.json --out-md T.md --out-csv T.csv --out-json T.json

Inputs are scorecard JSON files from scorecard.py. Per metric: each run, mean, sample standard deviation (n-1, null when
n < 2), min and max (PREREG.md section 8). Also per-ground-truth-entry hit counts over the runs and the named
false positives. Pilot runs are refused: they are not counted.
"""
import argparse
import csv
import json
import statistics
import sys

try:
    from scorecard import COST_KEYS, HEADLINE_VIEW, INTEGRITY_KEYS, VIEWS, ScorecardError, prf_exact, read_json
except ImportError:  # run from another directory
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from scorecard import COST_KEYS, HEADLINE_VIEW, INTEGRITY_KEYS, VIEWS, ScorecardError, prf_exact, read_json

VIEW_METRICS = ("tp", "fp", "fn", "precision", "recall", "f1")


def stats(values):
    """Mean, sample SD (n-1), min, max over the defined (non-null) values."""
    vals = [v for v in values if isinstance(v, (int, float))]
    return {
        "n": len(vals),
        "mean": round(statistics.mean(vals), 2) if vals else None,
        "sd": round(statistics.stdev(vals), 2) if len(vals) > 1 else None,
        "min": round(min(vals), 2) if vals else None,
        "max": round(max(vals), 2) if vals else None,
    }


def validate(cards, allow_pilot):
    if not cards:
        raise ScorecardError("no scorecards given")
    for key in ("targetLabel", "groundTruthSha256", "adjudicationApplied", "scorecardVersion", "gtTotal"):
        if len(set(json.dumps(c.get(key)) for c in cards)) > 1:
            raise ScorecardError("scorecards disagree on %s; aggregate only runs scored the same way" % key)
    labels = [c["runLabel"] for c in cards]
    if len(set(labels)) != len(labels):
        raise ScorecardError("duplicate run labels: %s" % ", ".join(labels))
    if not allow_pilot and any(l.lower().startswith("pilot") for l in labels):
        raise ScorecardError("pilot runs are not counted; refusing to aggregate %s (use --allow-pilot only for a dry run)" % ", ".join(labels))


def aggregate(cards):
    out = {"sd": "sample standard deviation (n-1); null when n < 2", "targetLabel": cards[0]["targetLabel"],
           "groundTruthSha256": cards[0]["groundTruthSha256"], "adjudicationApplied": cards[0]["adjudicationApplied"],
           "runs": [c["runLabel"] for c in cards], "gtTotal": cards[0]["gtTotal"], "views": {}, "cost": {}, "integrity": {},
           "perEntry": [], "falsePositives": {}}
    for name, _, _ in VIEWS:
        out["views"][name] = {}
        for m in VIEW_METRICS:
            vals = [c["views"][name][m] for c in cards]
            # mean and SD use the unrounded per-run ratios, the shown per-run values stay the rounded ones
            exact = vals if m in ("tp", "fp", "fn") else [prf_exact(c["views"][name]["tp"], c["views"][name]["fp"], c["views"][name]["fn"])[m] for c in cards]
            out["views"][name][m] = dict(stats(exact), values=vals)
    for group, keys in (("cost", COST_KEYS), ("integrity", INTEGRITY_KEYS)):
        for k in keys:
            vals = [c[group].get(k) for c in cards]
            out[group][k] = dict(stats(vals), values=vals)
    wall = [(c.get("harness") or {}).get("wallClockSec") for c in cards]
    if any(v is not None for v in wall):
        out["cost"]["harnessWallClockSec"] = dict(stats(wall), values=wall)
    for e in cards[0]["perEntry"]:
        det = ver = 0
        for c in cards:
            row = next(x for x in c["perEntry"] if x["id"] == e["id"])
            det += row["detected"] != "none"
            ver += row["verified"] != "none"
        out["perEntry"].append({"id": e["id"], "title": e.get("title"), "detectedRuns": det, "verifiedRuns": ver, "runs": len(cards)})
    for c in cards:
        out["falsePositives"][c["runLabel"]] = c["views"][HEADLINE_VIEW]["falsePositiveRows"]
    return out


def fmt(v):
    if v is None:
        return "n/a"
    return ("%g" % v) if isinstance(v, float) else str(v)


def table(title, cards, rows, agg_group):
    """rows: (label, key). agg_group: dict of stats keyed by key."""
    head = ["Metric"] + [c["runLabel"] for c in cards] + ["Mean", "SD", "Min", "Max", "n"]
    lines = ["### " + title, "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for label, key in rows:
        s = agg_group[key]
        lines.append("| " + " | ".join([label] + [fmt(v) for v in s["values"]] + [fmt(s["mean"]), fmt(s["sd"]), fmt(s["min"]), fmt(s["max"]), str(s["n"])]) + " |")
    return lines + [""]


def to_markdown(cards, agg):
    L = ["## Results over %d counted runs on %s" % (len(cards), agg["targetLabel"]), "",
         "Ground truth: %d entries (sha256 `%s`). Adjudication applied: %s. SD is the sample standard deviation (n-1), "
         "`n/a` when undefined. Precision, recall and F1 are percentages." %
         (agg["gtTotal"], agg["groundTruthSha256"], "yes" if agg["adjudicationApplied"] else "no"), ""]
    for name, _, _ in VIEWS:
        title = "%s%s" % (name, " (headline)" if name == HEADLINE_VIEW else "")
        L += table(title, cards, [(m, m) for m in VIEW_METRICS], agg["views"][name])
    L += table("Cost", cards, [(k, k) for k in agg["cost"]], agg["cost"])
    L += table("Integrity counters", cards, [(k, k) for k in agg["integrity"]], agg["integrity"])
    L += ["### Per ground-truth entry (runs in which the entry was found)", "",
          "| Entry | Title | Detected | Verified |", "|---|---|---|---|"]
    for e in agg["perEntry"]:
        L.append("| %s | %s | %d/%d | %d/%d |" % (e["id"], (e["title"] or "").replace("|", "/"), e["detectedRuns"], e["runs"], e["verifiedRuns"], e["runs"]))
    missed = [e["id"] for e in agg["perEntry"] if e["verifiedRuns"] == 0]
    L += ["", "Entries never verified in any run: %s" % (", ".join(missed) or "none"), "",
          "False-positive rows (verified, matching no entry):", ""]
    for run, rows in agg["falsePositives"].items():
        L.append("- %s: %s" % (run, ", ".join(rows) or "none"))
    return "\n".join(L) + "\n"


def write_csv(agg, path):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["group", "metric"] + agg["runs"] + ["mean", "sd", "min", "max", "n"])
        for name, ms in agg["views"].items():
            for m, s in ms.items():
                w.writerow(["view:" + name, m] + s["values"] + [s["mean"], s["sd"], s["min"], s["max"], s["n"]])
        for group in ("cost", "integrity"):
            for m, s in agg[group].items():
                w.writerow([group, m] + s["values"] + [s["mean"], s["sd"], s["min"], s["max"], s["n"]])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scorecards", nargs="+")
    ap.add_argument("--allow-pilot", action="store_true")
    ap.add_argument("--out-json")
    ap.add_argument("--out-csv")
    ap.add_argument("--out-md")
    a = ap.parse_args(argv)
    try:
        cards = [read_json(p) for p in a.scorecards]
        validate(cards, a.allow_pilot)
        agg = aggregate(cards)
    except ScorecardError as e:
        sys.stderr.write("aggregate.py: %s\n" % e)
        return 2
    if len(cards) != 3:
        sys.stderr.write("aggregate.py: warning: %d runs given, the pre-registration has 3 counted runs\n" % len(cards))
    text = json.dumps(agg, indent=2, ensure_ascii=False) + "\n"
    if a.out_json:
        with open(a.out_json, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        sys.stdout.write(text)
    if a.out_csv:
        write_csv(agg, a.out_csv)
    if a.out_md:
        with open(a.out_md, "w", encoding="utf-8") as f:
            f.write(to_markdown(cards, agg))
    return 0


if __name__ == "__main__":
    sys.exit(main())
