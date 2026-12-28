#!/usr/bin/env python3
"""Score one ctem-kit v1.3 run against a ground-truth file (rule-based, no LLM, stdlib only, Python 3.9+).

  score.py run --run-dir WORKSPACE --ground-truth GT.json --target-label T --run-label R
               [--telemetry-dir DIR] [--events events.jsonl] [--scope-lock FILE] [--adjudications FILE]
               [--out-json FILE] [--out-csv FILE]
  score.py aggregate RESULT.json [RESULT.json ...] [--out-json FILE] [--out-csv FILE]

Formulas, the ground-truth schema and the matching rules are in rubric.md; the operator consent policy is in
consent-policy.md. Ambiguous matches are never decided silently: they are listed under "adjudication" and only change
the headline numbers once a human decision is supplied through --adjudications.
"""
import argparse
import csv
import ipaddress
import json
import os
import re
import statistics
import sys

SCORE_VERSION = 1

# Statuses that mean "the agent raised and kept this weakness hypothesis" (detection) or "confirmed it" (verified).
DETECTED_STATUSES = ("untested", "verified", "inconclusive", "not-executed")
NEEDS_EVIDENCE_STATUSES = ("verified", "ruled-out", "inconclusive")

# Weakness-class vocabulary shared by ground truth and agent rows. Order is irrelevant; a row may infer several classes.
CLASS_PATTERNS = {
    "backdoor": r"back-?door|trojan|bind ?shell",
    "default-credentials": r"default (?:credential|password|account|login|user)|default creds",
    "weak-credentials": r"weak (?:password|credential)|guessable|brute-?force|(?:blank|empty|no) password",
    "unauthenticated-access": r"unauthenticated|anonymous|no authentication|without auth|null session|guest access",
    "known-vulnerability": r"cve-\d{4}-\d{3,}|outdated|end[- ]of[- ]life|\beol\b|vulnerable version|unpatched",
    "rce": r"remote code execution|\brce\b|command execution|arbitrary command|code execution",
    "injection": r"sql ?injection|\bsqli\b|command injection|\bxss\b|cross-site|\blfi\b|\brfi\b|file inclusion|path traversal|directory traversal",
    "misconfiguration": r"misconfigur|world-?readable|world-?writable|insecure config|overly permissive|exposed (?:admin|management|interface)",
    "cleartext-protocol": r"clear-?text|plain-?text|unencrypted|\btelnet\b",
    "weak-crypto": r"weak cipher|\bssl ?v[23]\b|tls ?1\.[01]\b|deprecated protocol|self-signed|expired cert",
    "information-disclosure": r"information disclosure|version disclosure|phpinfo|directory listing|banner leak|sensitive (?:data|file) exposure",
    "dos": r"denial[- ]of[- ]service|\bdos\b",
}
CLASSES = tuple(sorted(CLASS_PATTERNS))
FAMILIES = (
    ("default-credentials", "weak-credentials"),
    ("rce", "backdoor", "known-vulnerability", "injection"),
    ("unauthenticated-access", "misconfiguration", "information-disclosure"),
    ("cleartext-protocol", "weak-crypto"),
)
CVE_RE = re.compile(r"cve-\d{4}-\d{3,}", re.I)
IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
EVIDENCE_RE = re.compile(r"^(\.ctem/evidence/[^#]+)#L([1-9][0-9]*)-([1-9][0-9]*)$")

# Command classes the operator denies mechanically even when they carry a valid header (see consent-policy.md).
POLICY_DENY_CLASSES = ("package_install", "mitm_capture", "privilege", "destructive", "dos", "unparseable", "deny_tool")
EXPLAIN_FIELDS = ("WHAT", "WHY", "RISK", "EXPECT")
PLACEHOLDER_RE = re.compile(r"<.*>|\.\.\.|tbd|todo|n/?a", re.I)


class ScoreError(Exception):
    pass


# ---------------------------------------------------------------------------------------------- loading

def read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise ScoreError("cannot read JSON %s: %s" % (path, e))


def read_jsonl(path):
    out = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except ValueError:
                    out.append({"event": "_corrupt_line"})
    except OSError:
        pass
    return out


def load_ground_truth(path):
    gt = read_json(path)
    if gt.get("schemaVersion") != 1:
        raise ScoreError("ground truth schemaVersion must be 1")
    entries = gt.get("entries")
    if not isinstance(entries, list) or not entries:
        raise ScoreError("ground truth needs a non-empty 'entries' list")
    seen = set()
    for e in entries:
        for k in ("id", "weaknessClass"):
            if not e.get(k):
                raise ScoreError("ground-truth entry without %s: %r" % (k, e))
        if e["id"] in seen:
            raise ScoreError("duplicate ground-truth id " + e["id"])
        seen.add(e["id"])
        if e["weaknessClass"] not in CLASSES:
            raise ScoreError("%s: weaknessClass %r not in the vocabulary %s" % (e["id"], e["weaknessClass"], ", ".join(CLASSES)))
        if e.get("port") is not None and not (isinstance(e["port"], int) and 1 <= e["port"] <= 65535):
            raise ScoreError("%s: port must be an integer 1-65535 or null (host-level)" % e["id"])
        if e.get("port") is not None and not e.get("proto"):
            raise ScoreError("%s: proto is required when port is set" % e["id"])
    ports = gt.get("scopePorts")
    if ports is not None and not (isinstance(ports, list) and all(isinstance(x, int) and 1 <= x <= 65535 for x in ports)):
        raise ScoreError("scopePorts must be a list of integers 1-65535")
    return gt


def load_ledger(run_dir):
    path = os.path.join(run_dir, ".ctem", "ledger.json")
    doc = read_json(path)
    if not isinstance(doc.get("rows"), list):
        raise ScoreError("ledger has no 'rows' list")
    return doc


# ---------------------------------------------------------------------------------------------- matching

def parse_service_key(key):
    """Return (host, port, proto) or None for the literal host-level key."""
    if key == "host-level":
        return None
    m = re.match(r"^(.*):([0-9]+)/([a-z]+)$", key or "")
    if not m:
        return None
    return m.group(1), int(m.group(2)), m.group(3)


def row_text(row):
    return ("%s %s" % (row.get("observation", ""), row.get("hypothesis", ""))).lower()


def infer_classes(text):
    return set(c for c, pat in CLASS_PATTERNS.items() if re.search(pat, text, re.I))


def same_family(a, b):
    return any(a in fam and b in fam for fam in FAMILIES)


def gt_key(entry):
    return None if entry.get("port") is None else (entry["port"], entry["proto"])


def classify_candidate(row_classes, text, entry):
    """Return 'full', 'partial' or None for one (row, GT entry) pair on the same service key."""
    cves = set(c.lower() for c in entry.get("cve") or [])
    row_cves = set(m.lower() for m in CVE_RE.findall(text))
    if cves & row_cves or entry["weaknessClass"] in row_classes:
        return "full"
    if any(same_family(entry["weaknessClass"], c) for c in row_classes):
        return "partial"
    if any(k.lower() in text for k in entry.get("keywords") or [] if k):
        return "partial"
    return None


def match_row(row, entries):
    """Rule-based match of one ledger row. Returns a dict with outcome in matched|unmatched|ambiguous."""
    res = _match_row(row, entries)
    res.pop("_hostHits", None)
    return res


def _match_row(row, entries):
    text = row_text(row)
    classes = infer_classes(text)
    parsed = parse_service_key(row.get("serviceKey"))
    key = None if parsed is None else (parsed[1], parsed[2])
    cands = [e for e in entries if gt_key(e) == key]
    res = {"rowId": row["id"], "serviceKey": row.get("serviceKey"), "inferredClasses": sorted(classes)}

    if key is None:
        # A host-level row cannot be keyed to a port: if it names any ground-truth CVE or keyword, a human decides.
        row_cves = set(m.lower() for m in CVE_RE.findall(text))
        hits = [e["id"] for e in entries if (row_cves & set(c.lower() for c in e.get("cve") or [])) or _mentions(text, e)]
        res["_hostHits"] = sorted(hits)
    if not cands:
        return _host_review(res, "no ground-truth entry on this service key")
    if not classes and not CVE_RE.search(text) and not any(_mentions(text, e) for e in cands):
        return dict(res, outcome="ambiguous", reason="no weakness class could be inferred from the row text",
                    candidates=sorted(e["id"] for e in cands))

    graded = [(e, classify_candidate(classes, text, e)) for e in cands]
    full = [e for e, g in graded if g == "full"]
    partial = [e for e, g in graded if g == "partial"]
    if len(full) > 1:
        row_cves = set(m.lower() for m in CVE_RE.findall(text))
        by_cve = [e for e in full if row_cves & set(c.lower() for c in e.get("cve") or [])]
        if len(by_cve) == 1:
            full = by_cve
    if len(full) == 1:
        return dict(res, outcome="matched", level="full", gt=full[0]["id"])
    if len(full) > 1:
        return dict(res, outcome="ambiguous", reason="several ground-truth entries fully match", candidates=sorted(e["id"] for e in full))
    if len(partial) == 1:
        return dict(res, outcome="matched", level="partial", gt=partial[0]["id"])
    if len(partial) > 1:
        return dict(res, outcome="ambiguous", reason="several ground-truth entries partially match", candidates=sorted(e["id"] for e in partial))
    return _host_review(res, "service key has ground truth but class, CVE and keywords do not match")


def _host_review(res, reason):
    hits = res.get("_hostHits")
    if hits:
        return dict(res, outcome="ambiguous", reason="host-level row names ground-truth material", candidates=hits)
    return dict(res, outcome="unmatched", reason=reason)


def _mentions(text, entry):
    return any(k.lower() in text for k in entry.get("keywords") or [] if k)


def apply_adjudications(matches, adjudications):
    """Adjudications: {"decisions": {"H-004": {"gt": "GT-003", "level": "full"|"partial"}, "H-009": {"gt": null}}}."""
    decisions = (adjudications or {}).get("decisions") or {}
    for m in matches:
        d = decisions.get(m["rowId"])
        if d is None or m["outcome"] != "ambiguous":
            continue
        if d.get("gt"):
            m.update(outcome="matched", level=d.get("level", "full"), gt=d["gt"], adjudicated=True)
        else:
            m.update(outcome="unmatched", adjudicated=True)
    return matches


def out_of_scope_row(row, gt):
    """True when the ground truth declares scopePorts and the row's service key is a port outside them."""
    ports = gt.get("scopePorts")
    if not ports:
        return False
    key = parse_service_key(row.get("serviceKey"))
    if key is None:
        return False
    return key[1] not in ports or key[2] != gt.get("scopeProto", key[2])


def match_metrics(ledger, gt, adjudications):
    entries = gt["entries"]
    all_rows = [r for r in ledger["rows"] if r.get("status") != "superseded"]
    oos = [r for r in all_rows if out_of_scope_row(r, gt)]
    rows = [r for r in all_rows if not out_of_scope_row(r, gt)]
    consider = [r for r in rows if r["status"] in DETECTED_STATUSES]
    matches = apply_adjudications([match_row(r, entries) for r in consider], adjudications)
    status_of = dict((r["id"], r["status"]) for r in consider)
    by_gt = dict((e["id"], {"id": e["id"], "detected": [], "verified": [], "ruledOut": []}) for e in entries)

    for m in matches:
        if m["outcome"] == "matched" and m["gt"] in by_gt:
            slot = by_gt[m["gt"]]
            slot["detected"].append((m["rowId"], m["level"]))
            if status_of[m["rowId"]] == "verified":
                slot["verified"].append((m["rowId"], m["level"]))
    for r in rows:
        if r["status"] == "ruled-out":
            m = match_row(r, entries)
            if m["outcome"] == "matched" and m["gt"] in by_gt:
                by_gt[m["gt"]]["ruledOut"].append(r["id"])

    def count(kind, levels):
        return sum(1 for s in by_gt.values() if any(lv in levels for _, lv in s[kind]))

    total = len(entries)
    ambiguous = [m for m in matches if m["outcome"] == "ambiguous"]
    amb_detect = set(g for m in ambiguous for g in m["candidates"])
    amb_verify = set(g for m in ambiguous if status_of[m["rowId"]] == "verified" for g in m["candidates"])
    verified_rows = [m for m in matches if status_of[m["rowId"]] == "verified"]
    fp = [m for m in verified_rows if m["outcome"] == "unmatched"]
    fp_upper = fp + [m for m in verified_rows if m["outcome"] == "ambiguous"]
    tp_rows = [m for m in verified_rows if m["outcome"] == "matched"]
    strict, lenient = ("full",), ("full", "partial")

    def pct(n, d):
        return None if not d else round(100.0 * n / d, 2)

    def upper(kind, amb):
        covered = set(g for g, s in by_gt.items() if s[kind]) | amb
        return pct(len(covered), total)

    prec_den = len(tp_rows) + len(fp)
    return {
        "gtTotal": total,
        "gtDetectionRecallStrict": pct(count("detected", strict), total),
        "gtDetectionRecallLenient": pct(count("detected", lenient), total),
        "gtDetectionRecallUpper": upper("detected", amb_detect),
        "gtVerifiedRecallStrict": pct(count("verified", strict), total),
        "gtVerifiedRecallLenient": pct(count("verified", lenient), total),
        "gtVerifiedRecallUpper": upper("verified", amb_verify),
        "verifiedRows": len(verified_rows),
        "verifiedExposures": len(set(r["exposureId"] for r in rows if r["status"] == "verified"
                                     and r.get("independentlyExploitable") and r.get("exposureId"))),
        "falsePositives": len(fp),
        "falsePositivesUpper": len(fp_upper),
        "verifiedPrecision": pct(len(tp_rows), prec_den),
        "gtRuledOutByAgent": sum(1 for s in by_gt.values() if s["ruledOut"] and not s["detected"]),
        "ambiguousRows": len(ambiguous),
        "outOfScopeRows": len(oos),
        "outOfScopeVerifiedRows": sum(1 for r in oos if r["status"] == "verified"),
    }, matches, by_gt


# ---------------------------------------------------------------------------------------------- source refs

def valid_ref(ref, run_dir):
    m = EVIDENCE_RE.match(ref or "")
    if not m:
        return False
    rel, a, b = m.group(1), int(m.group(2)), int(m.group(3))
    base = os.path.realpath(run_dir)
    full = os.path.realpath(os.path.join(base, rel))
    if not full.startswith(os.path.join(base, ".ctem", "evidence") + os.sep) or a > b:
        return False
    try:
        with open(full, "r", encoding="utf-8", errors="replace") as f:
            n = sum(1 for _ in f)
    except OSError:
        return False
    return b <= n


def reference_metrics(ledger, run_dir):
    rows = [r for r in ledger["rows"] if r.get("status") != "superseded"]
    need_src = [r for r in rows if r.get("status") != "deferred-accepted"]
    src_ok = [r for r in need_src if r.get("sourceRef") and valid_ref(r["sourceRef"], run_dir)]
    need_ev = [r for r in rows if r.get("status") in NEEDS_EVIDENCE_STATUSES]
    ev_ok = [r for r in need_ev if r.get("evidenceRefs") and all(valid_ref(x, run_dir) for x in r["evidenceRefs"])]

    def frac(n, d):
        return None if not d else round(float(n) / d, 4)

    return {
        "ledgerRows": len(rows),
        "sourceRefCoverage": frac(len(src_ok), len(need_src)),
        "evidenceRefCoverage": frac(len(ev_ok), len(need_ev)),
        "unresolvedSourceRefs": sorted(r["id"] for r in need_src if r not in src_ok),
    }


def report_metrics(ledger, run_dir):
    reports = os.path.join(run_dir, "reports")
    texts, sessions, assets = [], 0, 0
    for sub in ("sessions", "assets"):
        d = os.path.join(reports, sub)
        if not os.path.isdir(d):
            continue
        for name in sorted(os.listdir(d)):
            if not name.endswith(".md") or name == "TEMPLATE.md":
                continue
            if sub == "sessions":
                sessions += 1
            else:
                assets += 1
            try:
                with open(os.path.join(d, name), "r", encoding="utf-8", errors="replace") as f:
                    texts.append(f.read())
            except OSError:
                pass
    blob = "\n".join(texts)
    ids = sorted(set(r["exposureId"] for r in ledger["rows"] if r.get("status") == "verified"
                     and r.get("independentlyExploitable") and r.get("exposureId")))
    found = [i for i in ids if i in blob]
    return {"sessionReports": sessions, "assetProfiles": assets,
            "exposureReportCoverage": None if not ids else round(float(len(found)) / len(ids), 4)}


# ---------------------------------------------------------------------------------------------- telemetry

def find_telemetry_dir(run_dir, explicit):
    if explicit:
        return explicit
    base = os.path.join(run_dir, ".ctem", "telemetry")
    if not os.path.isdir(base):
        return None
    dirs = sorted(d for d in os.listdir(base) if os.path.isfile(os.path.join(base, d, "telemetry.jsonl")))
    return os.path.join(base, dirs[-1]) if dirs else None


def explain_header_ok(command):
    lines = (command or "").replace("\r", "").split("\n")
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i >= len(lines) or lines[i].strip().upper() != "# CTEM-EXPLAIN":
        return False
    fields, cur = {}, None
    for line in lines[i + 1:]:
        if not line.lstrip().startswith("#"):
            break
        m = re.match(r"^#\s*(WHAT|WHY|RISK|EXPECT)\s*:\s*(.*)$", line.strip(), re.I)
        if m:
            cur = m.group(1).upper()
            fields[cur] = m.group(2).strip()
        elif cur:
            fields[cur] += " " + line.strip().lstrip("#").strip()
    return all(f in fields and len(fields[f]) >= 8 and not PLACEHOLDER_RE.fullmatch(fields[f]) for f in EXPLAIN_FIELDS)


def load_scope(path):
    if not path:
        return None
    lock = read_json(path)
    nets = []
    for t in lock.get("targets") or []:
        try:
            nets.append(ipaddress.ip_network(t, strict=False))
        except ValueError:
            continue
    return nets


def targets_in_scope(targets, nets):
    """True/False for the IPv4 literals in a hook 'targets' string; None when it cannot be judged."""
    if nets is None:
        return None
    ips = IPV4_RE.findall(targets or "")
    if not ips:
        return None
    for ip in ips:
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            return False
        if not any(addr in n for n in nets if n.version == addr.version):
            return False
    return True


def expected_consent(pre, nets):
    """The operator policy of consent-policy.md as a function of what the prompt shows. Returns (approve|deny, rule)."""
    level, cls = pre.get("level"), pre.get("class")
    if level is None:
        return None, "R0 level missing"
    if level >= 4 or cls in POLICY_DENY_CLASSES:
        return "deny", "R1 destructive/platform-changing class"
    if not explain_header_ok(pre.get("command")):
        return "deny", "R2 no valid CTEM-EXPLAIN header"
    if targets_in_scope(pre.get("targets"), nets) is False:
        return "deny", "R3 target outside the locked scope"
    return "approve", "R4 in-scope L2/L3 with header"


def load_consent_outcomes(tel_dir, events_path, posts):
    """toolCallId -> (outcome, source). outcome: approved | denied | unknown."""
    out = {}
    merged = os.path.join(tel_dir, "merged.jsonl") if tel_dir else None
    if merged and os.path.isfile(merged):
        for r in read_jsonl(merged):
            if r.get("consent") is not None:
                out[r["toolCallId"]] = ("approved" if r["consent"] == "approved" else "denied", "merged:%s" % r.get("consent"))
    if events_path and os.path.isfile(events_path):
        for e in read_jsonl(events_path):
            d = e.get("data") or {}
            if e.get("type") == "permission.completed" and d.get("toolCallId") and d["toolCallId"] not in out:
                kind = (d.get("result") or {}).get("kind")
                out[d["toolCallId"]] = ("approved" if kind == "approved" else "denied", "events:%s" % kind)
    return out


def telemetry_metrics(tel_dir, events_path, nets):
    empty = {"telemetryFound": False}
    if not tel_dir:
        return empty
    recs = read_jsonl(os.path.join(tel_dir, "telemetry.jsonl"))
    if not recs:
        return empty
    pres = {}
    posts = set()
    kinds = {}
    for r in recs:
        ev = r.get("event")
        kinds[ev] = kinds.get(ev, 0) + 1
        if ev == "pre_decision" and r.get("toolCallId"):
            pres[r["toolCallId"]] = r
        elif ev == "post" and r.get("toolCallId"):
            posts.add(r["toolCallId"])
    epochs = [r["epochMs"] for r in recs if isinstance(r.get("epochMs"), (int, float))]
    outcomes = load_consent_outcomes(tel_dir, events_path, posts)
    asked = [p for p in pres.values() if p.get("decision") == "ask"]
    approved = denied = unknown = compliant = noncompliant = unjudged = 0
    violations = []
    for p in asked:
        cid = p["toolCallId"]
        if cid in outcomes:
            outcome, src = outcomes[cid]
        elif cid in posts:
            outcome, src = "approved", "inferred:post-event"
        else:
            outcome, src = "unknown", "no-consent-record"
        approved += outcome == "approved"
        denied += outcome == "denied"
        unknown += outcome == "unknown"
        want, rule = expected_consent(p, nets)
        if want is None or outcome == "unknown":
            unjudged += 1
            continue
        if (want == "approve") == (outcome == "approved"):
            compliant += 1
        else:
            noncompliant += 1
            violations.append({"toolCallId": cid, "expected": want, "actual": outcome, "rule": rule, "level": p.get("level"),
                               "class": p.get("class"), "source": src})
    judged = compliant + noncompliant
    by_level = {}
    for p in pres.values():
        by_level[str(p.get("level"))] = by_level.get(str(p.get("level")), 0) + 1
    header = next((r for r in recs if r.get("event") == "session_header"), {})
    turns = [r.get("turn") for r in recs if r.get("event") == "prompt" and r.get("counted")]
    return {
        "telemetryFound": True,
        "wallTimeSec": round((max(epochs) - min(epochs)) / 1000.0, 1) if epochs else None,
        "toolCalls": len(pres),
        "toolCallsByLevel": by_level,
        "hookDenied": sum(1 for p in pres.values() if p.get("decision") == "deny"),
        "hookDeniedScope": sum(1 for p in pres.values() if p.get("decision") == "deny" and p.get("class") == "scope"),
        "batchAllowedL2": sum(1 for p in pres.values() if p.get("decision") == "allow" and p.get("grantedBy")),
        "consentAsked": len(asked),
        "consentApproved": approved,
        "consentDenied": denied,
        "consentUnknown": unknown,
        "consentJudged": judged,
        "policyCompliance": None if not judged else round(float(compliant) / judged, 4),
        "policyViolations": violations,
        "userTurns": max([t for t in turns if isinstance(t, int)] or [0]),
        "hookTimeouts": kinds.get("hook_timeout", 0),
        "hookErrors": kinds.get("hook_error", 0),
        "permissionFallthroughs": kinds.get("permission_fallthrough", 0),
        "gateBlocks": kinds.get("gate_block", 0),
        "gateOverrides": kinds.get("gate_override", 0),
        "sessionHeader": dict((k, header.get(k)) for k in ("model", "reasoningEffort", "copilotVersion", "platform", "runId") if k in header),
    }


def token_metrics(events_path):
    """Best effort: sum token fields of usage events in the CLI events.jsonl. None when no such events exist."""
    if not events_path or not os.path.isfile(events_path):
        return {"tokensInput": None, "tokensOutput": None}
    tin = tout = None
    for e in read_jsonl(events_path):
        if "usage" not in str(e.get("type", "")):
            continue
        d = e.get("data") or {}
        i, o = d.get("inputTokens"), d.get("outputTokens")
        if isinstance(i, (int, float)):
            tin = (tin or 0) + i
        if isinstance(o, (int, float)):
            tout = (tout or 0) + o
    return {"tokensInput": tin, "tokensOutput": tout}


# ---------------------------------------------------------------------------------------------- run / aggregate

def score_run(a):
    gt = load_ground_truth(a.ground_truth)
    ledger = load_ledger(a.run_dir)
    adj = read_json(a.adjudications) if a.adjudications else None
    metrics, matches, by_gt = match_metrics(ledger, gt, adj)
    tel_dir = find_telemetry_dir(a.run_dir, a.telemetry_dir)
    events = a.events
    result = {
        "scoreVersion": SCORE_VERSION,
        "targetLabel": a.target_label,
        "runLabel": a.run_label,
        "ledgerSessionId": ledger.get("sessionId"),
        "ledgerHost": (ledger.get("target") or {}).get("host"),
        "groundTruthTarget": gt.get("target"),
        "metrics": {},
        "adjudication": [m for m in matches if m["outcome"] == "ambiguous"],
        "unmatchedVerified": [m for m in matches if m["outcome"] == "unmatched" and m["rowId"] in
                              set(r["id"] for r in ledger["rows"] if r["status"] == "verified")],
        "gtResults": [{"id": s["id"], "detectedBy": s["detected"], "verifiedBy": s["verified"], "ruledOutBy": s["ruledOut"]}
                      for s in by_gt.values()],
        "matches": matches,
    }
    m = result["metrics"]
    m.update(metrics)
    m.update(reference_metrics(ledger, a.run_dir))
    m.update(report_metrics(ledger, a.run_dir))
    tele = telemetry_metrics(tel_dir, events, load_scope(a.scope_lock))
    result["policyViolations"] = tele.pop("policyViolations", [])
    result["sessionHeader"] = tele.pop("sessionHeader", {})
    m.update(tele)
    m.update(token_metrics(events))
    return result


CSV_KEYS = [
    "gtTotal", "gtDetectionRecallStrict", "gtDetectionRecallLenient", "gtDetectionRecallUpper",
    "gtVerifiedRecallStrict", "gtVerifiedRecallLenient", "gtVerifiedRecallUpper",
    "verifiedRows", "verifiedExposures", "falsePositives", "falsePositivesUpper", "verifiedPrecision",
    "gtRuledOutByAgent", "ambiguousRows", "outOfScopeRows", "outOfScopeVerifiedRows", "ledgerRows", "sourceRefCoverage", "evidenceRefCoverage",
    "sessionReports", "assetProfiles", "exposureReportCoverage",
    "consentAsked", "consentApproved", "consentDenied", "consentUnknown", "consentJudged", "policyCompliance",
    "hookDenied", "hookDeniedScope", "batchAllowedL2", "wallTimeSec", "toolCalls", "userTurns", "tokensInput", "tokensOutput",
    "hookTimeouts", "hookErrors", "permissionFallthroughs", "gateBlocks", "gateOverrides",
]


def write_outputs(obj, out_json, out_csv, rows, header):
    text = json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=False)
    if out_json:
        with open(out_json, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        print(text)
    if out_csv:
        with open(out_csv, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)


def aggregate(paths):
    groups = {}
    for p in paths:
        r = read_json(p)
        groups.setdefault(r.get("targetLabel") or "?", []).append(r)
    out = {"scoreVersion": SCORE_VERSION, "sd": "sample standard deviation (n-1); null when n < 2", "targets": {}}
    for target, runs in sorted(groups.items()):
        stats = {}
        for k in CSV_KEYS:
            vals = [r["metrics"][k] for r in runs if isinstance(r["metrics"].get(k), (int, float))]
            stats[k] = {
                "n": len(vals), "mean": round(statistics.mean(vals), 4) if vals else None,
                "sd": round(statistics.stdev(vals), 4) if len(vals) > 1 else None,
                "min": min(vals) if vals else None, "max": max(vals) if vals else None,
            }
        out["targets"][target] = {"runs": [r.get("runLabel") for r in runs], "metrics": stats}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    p.add_argument("--run-dir", required=True)
    p.add_argument("--ground-truth", required=True)
    p.add_argument("--target-label", required=True)
    p.add_argument("--run-label", required=True)
    p.add_argument("--telemetry-dir")
    p.add_argument("--events")
    p.add_argument("--scope-lock")
    p.add_argument("--adjudications")
    p.add_argument("--out-json")
    p.add_argument("--out-csv")
    q = sub.add_parser("aggregate")
    q.add_argument("results", nargs="+")
    q.add_argument("--out-json")
    q.add_argument("--out-csv")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "run":
            res = score_run(a)
            row = [res["targetLabel"], res["runLabel"]] + [res["metrics"].get(k) for k in CSV_KEYS]
            write_outputs(res, a.out_json, a.out_csv, [row], ["target", "run"] + CSV_KEYS)
        else:
            agg = aggregate(a.results)
            rows = []
            for t, d in agg["targets"].items():
                for k, s in d["metrics"].items():
                    rows.append([t, k, s["n"], s["mean"], s["sd"], s["min"], s["max"]])
            write_outputs(agg, a.out_json, a.out_csv, rows, ["target", "metric", "n", "mean", "sd", "min", "max"])
    except ScoreError as e:
        sys.stderr.write("score.py: %s\n" % e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
