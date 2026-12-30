"""Validator for the machine-readable ledger (.ctem/ledger.json), stdlib only (Python 3.9+).

The shape rules come from .ctem/schema/ledger.schema.json through a small JSON Schema interpreter, so the schema is the
single source of truth. On top of the shape this module checks what a schema cannot: that evidence files exist and the
cited lines are in range, that consent references resolve to events recorded by the hook telemetry (right kind, bound
to the same service or hypothesis), row immutability against the last snapshot, the hash-chained snapshot history,
and the per-phase acceptance conditions.

Scope of the mechanical checks: they establish *source-reference coverage* (every claim points at a real file range or
a recorded consent event). They do NOT establish that the cited material supports the claim; that stays a post-hoc
human audit item.
"""
import hashlib
import ipaddress
import glob
import json
import os
import re
from pathlib import Path

from .common import repo_root, state_session_id  # noqa: F401 (state_session_id is re-exported)

SCHEMA_PATH = Path(__file__).resolve().parent.parent.parent / "schema" / "ledger.schema.json"
DECLINE_WINDOW_MS = int(os.environ.get("CTEM_DECLINE_WINDOW_S", "180")) * 1000
EVIDENCE_PREFIX = ".ctem/evidence/"
TERMINAL = ("verified", "ruled-out", "inconclusive", "not-executed", "deferred-accepted", "superseded")
FILLER_PHRASES = ("insufficient data", "not checked", "not tested", "n/a", "na", "tbd", "todo", "none", "unknown",
                  "nothing to report", "nothing notable", "no result", "no results", "no data", "to be determined")
REF_RE = re.compile(r"^(\.ctem/evidence/.+)#L([0-9]+)-([0-9]+)$")
KEY_RE = re.compile(r"^(?P<host>.+):(?P<port>[0-9]+)/(?P<proto>[a-z]+)$")


# ---------------------------------------------------------------- JSON Schema subset

class _DupKey(Exception):
    pass


def _no_dups(pairs):
    seen = {}
    for k, v in pairs:
        if k in seen:
            raise _DupKey(k)
        seen[k] = v
    return seen


def load_ledger(path):
    """Return (doc, violations). Violations are (code, message) tuples."""
    try:
        raw = Path(path).read_bytes()
    except OSError as e:
        return None, [("ledger_unreadable", "cannot read %s: %s" % (path, e))]
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_no_dups), []
    except _DupKey as e:
        return None, [("json_duplicate_key", "ledger.json has the duplicate key %s; keys must be unique" % e)]
    except (ValueError, UnicodeDecodeError) as e:
        return None, [("json_invalid", "ledger.json is not valid UTF-8 JSON (%s). Use scripts/ctem-ledger.py to write it" % e)]


def load_schema():
    with open(str(SCHEMA_PATH), "r", encoding="utf-8") as f:
        return json.load(f)


def _type_ok(v, t):
    if t == "object":
        return isinstance(v, dict)
    if t == "array":
        return isinstance(v, list)
    if t == "string":
        return isinstance(v, str)
    if t == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "boolean":
        return isinstance(v, bool)
    if t == "null":
        return v is None
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    return False


def _resolve(root, ref):
    node = root
    for part in ref.lstrip("#/").split("/"):
        node = node[part]
    return node


def _py_pattern(p):
    return p.replace("$", r"\Z")


def schema_errors(inst, schema, root, path="$"):
    """Return a list of 'path: message' strings (empty when valid). Supports the keywords the ledger schema uses."""
    if "$ref" in schema:
        return schema_errors(inst, _resolve(root, schema["$ref"]), root, path)
    errs = []
    if "type" in schema and not _type_ok(inst, schema["type"]):
        return ["%s: expected %s" % (path, schema["type"])]
    if "const" in schema and (inst != schema["const"] or type(inst) is not type(schema["const"])):
        errs.append("%s: must be %r" % (path, schema["const"]))
    if "enum" in schema and inst not in schema["enum"]:
        errs.append("%s: %r is not one of %s" % (path, inst, ", ".join(map(str, schema["enum"]))))
    if isinstance(inst, str):
        if "minLength" in schema and len(inst) < schema["minLength"]:
            errs.append("%s: must not be empty" % path)
        if "maxLength" in schema and len(inst) > schema["maxLength"]:
            errs.append("%s: longer than %d characters" % (path, schema["maxLength"]))
        if "pattern" in schema and not re.search(_py_pattern(schema["pattern"]), inst):
            errs.append("%s: %r does not match the required format" % (path, inst[:60]))
    if isinstance(inst, int) and not isinstance(inst, bool) and "minimum" in schema and inst < schema["minimum"]:
        errs.append("%s: must be >= %s" % (path, schema["minimum"]))
    if isinstance(inst, list):
        if "minItems" in schema and len(inst) < schema["minItems"]:
            errs.append("%s: needs at least %d item(s)" % (path, schema["minItems"]))
        if schema.get("uniqueItems") and len(set(json.dumps(x, sort_keys=True) for x in inst)) != len(inst):
            errs.append("%s: items must be unique" % path)
        if "items" in schema:
            for i, item in enumerate(inst):
                errs += schema_errors(item, schema["items"], root, "%s[%d]" % (path, i))
    if isinstance(inst, dict):
        props = schema.get("properties", {})
        for k in schema.get("required", []):
            if k not in inst:
                errs.append("%s: missing required field '%s'" % (path, k))
        for k, v in inst.items():
            if k in props:
                errs += schema_errors(v, props[k], root, "%s.%s" % (path, k))
            elif schema.get("additionalProperties") is False:
                errs.append("%s: unknown field '%s'" % (path, k))
    if "oneOf" in schema:
        ok = [s for s in schema["oneOf"] if not schema_errors(inst, s, root, path)]
        if len(ok) != 1:
            errs.append("%s: value %r does not match any allowed form" % (path, inst if not isinstance(inst, (dict, list)) else "..."))
    for sub in schema.get("allOf", []):
        errs += schema_errors(inst, sub, root, path)
    if "if" in schema:
        if not schema_errors(inst, schema["if"], root, path):
            if "then" in schema:
                errs += schema_errors(inst, schema["then"], root, path)
        elif "else" in schema:
            errs += schema_errors(inst, schema["else"], root, path)
    return errs


# ---------------------------------------------------------------- helpers

def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def snapshot_digest(prev, snap):
    body = {k: v for k, v in snap.items() if k != "digest"}
    return hashlib.sha256((prev + canon(body)).encode("utf-8")).hexdigest()


def snapshot_rows(rows):
    keys = ("id", "serviceKey", "observation", "hypothesis", "sourceRef", "carriedFrom", "status")
    return [{k: r.get(k) for k in keys} for r in rows]


def canonical_host_problem(host):
    """None when the host is canonical (IPv4 dotted decimal without leading zeros, RFC 5952 IPv6, lowercase name)."""
    if host.startswith("["):
        inner = host[1:-1]
        try:
            ip = ipaddress.IPv6Address(inner)
        except ValueError:
            return "not a valid IPv6 address"
        return None if str(ip) == inner else "IPv6 must be written in RFC 5952 form: [%s]" % ip
    if re.match(r"^[0-9.]+$", host):
        parts = host.split(".")
        if len(parts) != 4 or any(not p or int(p) > 255 or str(int(p)) != p for p in parts):
            return "IPv4 must be four octets 0-255 without leading zeros"
    return None


def key_problem(key):
    if key == "host-level":
        return None
    m = KEY_RE.match(key)
    if not m:
        return "format is <host>:<port>/<proto>"
    if not 1 <= int(m.group("port")) <= 65535:
        return "port must be 1-65535"
    return canonical_host_problem(m.group("host"))


def key_host(key):
    m = KEY_RE.match(key)
    return m.group("host") if m else None


def _norm_text(s):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s/]", " ", s.lower())).strip()


def is_filler(text, service_key=None):
    n = _norm_text(text)
    if not n:
        return True
    if n in FILLER_PHRASES:
        return True
    # A multi-word filler phrase that opens the text counts when at most three words follow it
    # ("not tested yet"); a phrase merely contained in a longer sentence is real content.
    if any(" " in p and n.startswith(p + " ") and len(n[len(p):].split()) <= 3 for p in FILLER_PHRASES):
        return True
    if service_key:
        m = KEY_RE.match(service_key)
        forms = {service_key, "%s:%s" % (m.group("host"), m.group("port")) if m else "",
                 "%s/%s" % (m.group("port"), m.group("proto")) if m else "", m.group("port") if m else ""}
        if n.replace(" ", "") in {_norm_text(f).replace(" ", "") for f in forms if f}:
            return True
    return False


# ---------------------------------------------------------------- context (files, telemetry, scope lock)

class Context(object):
    def __init__(self, root=None, events=None, lock=None, head=None, state_text=None, pending_gap_ids=()):
        self.root = Path(root) if root else repo_root()
        self._events = events
        self.lock = lock
        self.head = head
        self.state_text = state_text
        # toolCallIds of accept-gap calls that are running right now (asked and approved, no post yet): accepted provisionally.
        # The post-write and stop validations run without this set and reject the gap when the post never came or failed.
        self.pending_gap_ids = set(pending_gap_ids)
        self._lines = {}
        self._injected = events is not None
        self.session_id = None

    def bind(self, session_id):
        """Resolve consent references for this assessment session: earlier runs contribute only records stamped with it.
        Injected events (tests, fixtures) are used as given."""
        if self._injected or session_id == self.session_id:
            return
        self.session_id = session_id
        self._events = None

    @property
    def events(self):
        if self._events is None:
            self._events = read_events(self.session_id, root=self.root)
        return self._events

    def line_count(self, rel):
        """Number of lines of an evidence file, or an error string."""
        if rel in self._lines:
            return self._lines[rel]
        if ".." in rel.split("/") or not rel.startswith(EVIDENCE_PREFIX):
            res = "path must stay under .ctem/evidence/"
        else:
            base = os.path.realpath(str(self.root / ".ctem" / "evidence"))
            full = os.path.realpath(str(self.root / rel))
            if not (full + os.sep).startswith(base + os.sep) or full == base:
                res = "resolves outside .ctem/evidence/"
            elif not os.path.isfile(full):
                res = "file does not exist"
            else:
                try:
                    data = Path(full).read_bytes()
                    res = data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)
                except OSError as e:
                    res = "cannot be read (%s)" % e
        self._lines[rel] = res
        return res


def _read_jsonl(path):
    out = []
    try:
        with open(str(path), "r", encoding="utf-8") as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, dict):
                    out.append(rec)
    except OSError:
        pass
    return out


def _by_call(records):
    groups = {}
    for r in records:
        if r.get("toolCallId"):
            groups.setdefault(r["toolCallId"], []).append(r)
    return groups


def read_events(session_id=None, root=None, earlier_runs=True):
    """Hook telemetry used to resolve consent references.

    Without a session id: the current run's records, as written. With one, consent evidence is bound to that assessment:
    - current run: records stamped with this session or unstamped (written while ctem-state.md had no Session ID); a tool
      call with any record stamped for another session is dropped;
    - earlier runs (the other directories under .ctem/telemetry/, only when earlier_runs): a tool call counts only when
      every one of its records is stamped with this session. Unstamped legacy records cannot be attributed to a session and
      are never used;
    - a toolCallId seen in more than one run is ambiguous and dropped everywhere.
    The result is audit evidence of past decisions only; it never grants anything (grants live in the current run's grants.json).
    """
    from . import telemetry
    cur_path = telemetry.telemetry_path()
    current = _read_jsonl(cur_path)
    if session_id is None:
        return current
    field = telemetry.CTEM_SESSION_FIELD
    cur_groups = _by_call(current)
    drop = set(tid for tid, recs in cur_groups.items() if any(r.get(field) not in (None, session_id) for r in recs))
    seen = dict((tid, 1) for tid in cur_groups)
    earlier = []
    if earlier_runs:
        base = Path(root) if root else repo_root()
        cur_real = os.path.realpath(str(cur_path))
        for p in sorted(glob.glob(str(base / ".ctem" / "telemetry" / "*" / "telemetry.jsonl"))):
            if os.path.realpath(p) == cur_real:
                continue
            for tid, recs in _by_call(_read_jsonl(p)).items():
                seen[tid] = seen.get(tid, 0) + 1
                if all(r.get(field) == session_id for r in recs):
                    earlier += recs
    drop |= set(tid for tid, n in seen.items() if n > 1)
    earlier = sorted((r for r in earlier if r["toolCallId"] not in drop), key=lambda r: r.get("epochMs") or 0)
    return earlier + [r for r in current if r.get("toolCallId") not in drop]


def tool_calls(events):
    """toolCallId -> {'pre': decision record, 'post': record or None, 'ageMs': ms between the ask and the newest event, or None}."""
    calls = {}
    stamps = [e["epochMs"] for e in events if isinstance(e.get("epochMs"), (int, float))]
    newest = max(stamps) if stamps else None
    for i, e in enumerate(events):
        tid = e.get("toolCallId")
        if not tid:
            continue
        c = calls.setdefault(tid, {"pre": None, "post": None, "idx": i})
        if e.get("event") == "pre_decision":
            c["pre"], c["idx"] = e, i
        elif e.get("event") in ("post", "post_failure"):
            c["post"] = e
    for c in calls.values():
        t0 = (c["pre"] or {}).get("epochMs")
        c["ageMs"] = max(0, newest - t0) if isinstance(t0, (int, float)) and newest is not None else None
    return calls


def event_kinds(call):
    pre, post = call.get("pre"), call.get("post")
    kinds = set()
    if not pre:
        return kinds
    dec, level = pre.get("decision"), pre.get("level") or 0
    if dec in ("ask", "allow") and level >= 2 and post and post.get("event") == "post" and post.get("exitCode") in (None, 0):
        kinds.add("approved")
        if "ctem-ledger.py accept-gap" in (pre.get("command") or ""):
            kinds.add("accepted-gap")
    # An ask without a post is a decline only after the window has passed with the log still moving on: a command the user
    # approved and that is still running has no post yet and must not be mistaken for a decline.
    if dec == "deny" or (dec == "ask" and not post and (call.get("ageMs") or 0) >= DECLINE_WINDOW_MS):
        kinds.add("denied")
    return kinds


def bound_to(call, service_key, hyp_id=None):
    """True when the recorded command names this hypothesis, or both the host and the port of the service key."""
    pre = call.get("pre") or {}
    text = "%s %s" % (pre.get("command") or "", pre.get("targets") or "")
    if hyp_id and re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(hyp_id), text):
        return True
    m = KEY_RE.match(service_key or "")
    if not m:
        return False
    if service_key in text:
        return True
    host = m.group("host").strip("[]").lower()
    return host in text.lower() and re.search(r"(?<![\d.])%s(?![\d.])" % m.group("port"), text) is not None


def consent_ids_used(doc, skip_row=None):
    """toolCallIds already cited as consent by other rows or scope entries."""
    used = set(e["gapRef"]["id"] for e in doc["scope"] if e.get("gapRef"))
    used |= set(r["consentRef"]["id"] for r in doc["rows"] if r.get("consentRef") and r["id"] != skip_row)
    return used


def find_consent(events, kind, service_key, hyp_id=None, exclude=()):
    """Latest unused toolCallId whose event has `kind` and is bound to the service/hypothesis (used by the helper CLI)."""
    best = None
    for tid, call in tool_calls(events).items():
        if tid not in exclude and kind in event_kinds(call) and bound_to(call, service_key, hyp_id):
            if best is None or call["idx"] > best[1]:
                best = (tid, call["idx"])
    return best[0] if best else None


# ---------------------------------------------------------------- reference checks

def _ref_problem(ctx, ref):
    m = REF_RE.match(ref)
    if not m:
        return "is not <relpath>#L<start>-<end> under .ctem/evidence/"
    start, end = int(m.group(2)), int(m.group(3))
    n = ctx.line_count(m.group(1))
    if isinstance(n, str):
        return "%s %s" % (m.group(1), n)
    if start < 1 or end < start:
        return "line range L%d-%d is invalid" % (start, end)
    if end > n:
        return "line range L%d-%d is outside %s (%d line(s))" % (start, end, m.group(1), n)
    return None


def _consent_problem(ctx, ref, service_key, hyp_id, calls):
    call = calls.get(ref["id"])
    if not call or not call.get("pre"):
        return "consent event %s was not recorded by the hook telemetry" % ref["id"]
    pending = (ref["kind"] == "accepted-gap" and ref["id"] in ctx.pending_gap_ids and not call.get("post")
               and call["pre"].get("decision") == "ask" and "ctem-ledger.py accept-gap" in (call["pre"].get("command") or ""))
    if ref["kind"] not in event_kinds(call) and not pending:
        return "event %s is not a recorded '%s' decision" % (ref["id"], ref["kind"])
    if not bound_to(call, service_key, hyp_id):
        return "event %s is not bound to %s (its command must name the service host and port%s)" % (
            ref["id"], service_key, " or " + hyp_id if hyp_id else "")
    return None


def check_references(doc, ctx):
    ctx.bind(doc["sessionId"])
    v = []
    calls = None
    for e in doc["scope"]:
        if e.get("probeRef"):
            p = _ref_problem(ctx, e["probeRef"])
            if p:
                v.append(("probe_ref", "scope %s probeRef %s" % (e["serviceKey"], p)))
        if e.get("gapRef"):
            calls = calls or tool_calls(ctx.events)
            p = _consent_problem(ctx, e["gapRef"], e["serviceKey"], None, calls)
            if p:
                v.append(("consent_ref", "scope %s gapRef: %s" % (e["serviceKey"], p)))
    cited = {}
    for r in doc["rows"]:
        ref = r.get("consentRef")
        if ref:
            if ref["id"] in cited:
                v.append(("consent_reused", "%s consentRef %s was already used by %s; every row needs its own recorded decision" % (r["id"], ref["id"], cited[ref["id"]])))
            cited.setdefault(ref["id"], r["id"])
    for r in doc["rows"]:
        for field in ["sourceRef"] + ["evidenceRefs"]:
            refs = [r.get(field)] if field == "sourceRef" else r.get(field, [])
            for ref in refs:
                if ref:
                    p = _ref_problem(ctx, ref)
                    if p:
                        v.append(("evidence_ref", "%s %s %s" % (r["id"], field, p)))
        if r.get("consentRef"):
            calls = calls or tool_calls(ctx.events)
            p = _consent_problem(ctx, r["consentRef"], r["serviceKey"], r["id"], calls)
            if p:
                v.append(("consent_ref", "%s consentRef: %s" % (r["id"], p)))
    return v


def ref_ok_rows(doc, ctx):
    """Ids of rows whose sourceRef resolves (used by coverage)."""
    return set(r["id"] for r in doc["rows"] if r.get("sourceRef") and _ref_problem(ctx, r["sourceRef"]) is None)


# ---------------------------------------------------------------- semantic and history checks

def check_semantics(doc, ctx):
    v = []
    host = doc["target"]["host"]
    p = canonical_host_problem(host)
    if p:
        v.append(("target_host", "target.host %s: %s" % (host, p)))
    sid = state_session_id(ctx.state_text)
    if sid is not None and sid != doc["sessionId"]:
        v.append(("session_mismatch", "ledger sessionId %s does not match Session ID %s in ctem-state.md; archive the old ledger with "
                  "'ctem-ledger.py archive' and start the new one with 'ctem-ledger.py init --archive --session %s --host <host>'" % (doc["sessionId"], sid, sid)))
    inv = {}
    for e in doc["scope"]:
        k = e["serviceKey"]
        if k in inv:
            v.append(("duplicate_scope", "scope entry %s appears twice" % k))
        inv[k] = e
        p = key_problem(k)
        if p:
            v.append(("service_key", "scope %s: %s" % (k, p)))
        elif k != "host-level" and key_host(k) != host:
            v.append(("foreign_host", "scope %s is not a service of target %s" % (k, host)))
    ids = {}
    for r in doc["rows"]:
        if r["id"] in ids:
            v.append(("duplicate_id", "Hyp ID %s appears twice" % r["id"]))
        ids[r["id"]] = r
    for r in doc["rows"]:
        k = r["serviceKey"]
        p = key_problem(k)
        if p:
            v.append(("service_key", "%s serviceKey %s: %s" % (r["id"], k, p)))
        elif k != "host-level" and key_host(k) != host:
            v.append(("foreign_host", "%s serviceKey %s is not a service of target %s" % (r["id"], k, host)))
        elif k != "host-level" and k not in inv:
            v.append(("unknown_service", "%s serviceKey %s is not in the scope inventory; add it with 'ctem-ledger.py scope'" % (r["id"], k)))
        cf = r.get("carriedFrom")
        if cf:
            if cf == r["id"] or cf not in ids:
                v.append(("carried_from", "%s carriedFrom %s does not name another existing row" % (r["id"], cf)))
            elif ids[cf]["status"] != "superseded":
                v.append(("carried_not_superseded", "%s carries from %s, which must have status superseded" % (r["id"], cf)))
        if r["status"] == "superseded":
            for sid in r.get("supersededBy", []):
                t = ids.get(sid)
                if t is None or sid == r["id"]:
                    v.append(("superseded_by", "%s supersededBy %s does not name another existing row" % (r["id"], sid)))
                elif t.get("carriedFrom") != r["id"]:
                    v.append(("superseded_link", "%s is superseded by %s, but %s.carriedFrom is not %s" % (r["id"], sid, sid, r["id"])))
        if r["observation"].strip() == "" or is_filler(r["observation"], k):
            v.append(("filler", "%s observation is a placeholder (%r); record what was actually seen, or defer the gap with accept-gap" % (r["id"], r["observation"][:40])))
        if r["status"] in ("verified", "ruled-out", "inconclusive") and is_filler(r.get("reason", ""), None):
            v.append(("filler", "%s reason is a placeholder; state what was done and what it showed" % r["id"]))
        if r.get("sourceRef") is None and r["status"] != "deferred-accepted":
            v.append(("source_ref", "%s: only a deferred-accepted gap row may have sourceRef null" % r["id"]))
    for s in doc["scope"]:
        if ctx.lock is not None and s["inScope"] in ("yes", "user-added") and s["serviceKey"] != "host-level":
            m = KEY_RE.match(s["serviceKey"])
            if m and not (ctx.lock.host_ok(m.group("host")) and ctx.lock.port_ok(int(m.group("port")))):
                v.append(("outside_lock", "scope %s is in scope in the ledger but outside .ctem/scope.lock.json" % s["serviceKey"]))
    return v


def check_history(doc, ctx):
    """Snapshot chain integrity, append-only head, immutability and status rules against the last snapshot."""
    v = []
    snaps = doc["snapshots"]
    prev = "genesis"
    for i, s in enumerate(snaps):
        if s["seq"] != i + 1:
            v.append(("snapshot_seq", "snapshot #%d has seq %d; seq must run 1,2,3,... without gaps" % (i + 1, s["seq"])))
        if s["prevDigest"] != prev or s["digest"] != snapshot_digest(prev, s):
            v.append(("snapshot_chain", "snapshot seq %d was edited or re-ordered (digest chain is broken); snapshots are append-only" % s["seq"]))
            break
        prev = s["digest"]
    head = ctx.head
    if head and not any(s["seq"] == head.get("seq") and s["digest"] == head.get("digest") for s in snaps):
        v.append(("snapshot_head", "snapshot seq %s that the hook recorded earlier is missing or changed; snapshot history may not be rewritten" % head.get("seq")))
    if not snaps:
        return v
    last = snaps[-1]
    cur = {r["id"]: r for r in doc["rows"]}
    for old in last["rows"]:
        r = cur.get(old["id"])
        if r is None:
            v.append(("row_deleted", "%s was in snapshot %d but is gone; rows are never deleted" % (old["id"], last["seq"])))
            continue
        for f in ("serviceKey", "observation", "hypothesis", "sourceRef", "carriedFrom"):
            if r.get(f) != old.get(f):
                v.append(("immutable_changed", "%s.%s changed since snapshot %d; write a new row with carriedFrom=%s and mark %s superseded instead" % (
                    old["id"], f, last["seq"], old["id"], old["id"])))
        if old["status"] == "superseded" and r["status"] != "superseded":
            v.append(("status_regression", "%s was superseded in snapshot %d and cannot change status" % (old["id"], last["seq"])))
    return v


# ---------------------------------------------------------------- phase acceptance

def coverage(doc, ctx):
    """Source-reference coverage of the scope inventory. 'covered' is not the same as evidence-backed."""
    ctx.bind(doc["sessionId"])
    refs_ok = ref_ok_rows(doc, ctx)
    out = {"referenced": [], "probed_no_open": [], "accepted_gap": [], "uncovered": [], "denominator": 0}
    calls = None
    for e in doc["scope"]:
        if e["inScope"] not in ("yes", "user-added"):
            continue
        out["denominator"] += 1
        k = e["serviceKey"]
        mine = [r for r in doc["rows"] if r["serviceKey"] == k and r["status"] != "superseded"]
        backed = [r for r in mine if r["id"] in refs_ok and not is_filler(r["observation"], k)]
        gap_rows = [r for r in mine if r["status"] == "deferred-accepted" and r.get("consentRef")]
        if e["probeState"] == "open":
            if backed:
                out["referenced"].append(k)
                continue
        elif e["probeState"] in ("closed", "filtered"):
            if e.get("probeRef") and _ref_problem(ctx, e["probeRef"]) is None:
                out["probed_no_open"].append(k)
                continue
        calls = calls or tool_calls(ctx.events)
        if any(_consent_problem(ctx, r["consentRef"], k, r["id"], calls) is None and r["consentRef"]["kind"] == "accepted-gap" for r in gap_rows):
            out["accepted_gap"].append(k)
        else:
            out["uncovered"].append(k)
    return out


def acceptance(doc, ctx, phase):
    """Phase acceptance. Discovery: coverage only (untested rows are fine). Validation: coverage plus resolution.
    Mobilization: fix-check rows only. Other phases have no ledger gate."""
    v = []
    if phase in ("Discovery", "Validation"):
        if phase == "Discovery" and not doc["scope"]:
            v.append(("empty_inventory", "Discovery needs a scope inventory; register each in-scope service with 'ctem-ledger.py scope'"))
        cov = coverage(doc, ctx)
        for k in cov["uncovered"]:
            v.append(("coverage_gap", "in-scope service %s has no source-referenced row, closed/filtered probe record or accepted gap. "
                      "In the ledger, add a row with a real evidence reference ('ctem-ledger.py add'), record the probe result ('ctem-ledger.py scope'), "
                      "or ask the user via 'ctem-ledger.py accept-gap'" % k))
    if phase == "Validation":
        if not doc["scope"]:
            v.append(("empty_inventory", "Validation needs a scope inventory; run Discovery first or invoke Failure Protection (BLOCKED)"))
        for r in doc["rows"]:
            if r["status"] == "untested":
                v.append(("unresolved", "%s is still untested in the ledger; use ctem-ledger.py update-status to drive it to verified, ruled-out, inconclusive, not-executed or deferred-accepted" % r["id"]))
    if phase in ("Validation", "Mobilization"):
        inv = {e["serviceKey"]: e for e in doc["scope"]}
        for r in doc["rows"]:
            e = inv.get(r["serviceKey"])
            if e and e["inScope"] in ("no", "unexpected") and r["status"] in ("verified", "ruled-out", "inconclusive"):
                v.append(("out_of_scope_tested", "%s was tested on %s, which is marked %s; get the user's in-scope approval first" % (r["id"], r["serviceKey"], e["inScope"])))
    if phase == "Mobilization":
        vals = [s for s in doc["snapshots"] if s["phase"] == "Validation"]
        if vals:
            cur = {r["id"]: r for r in doc["rows"]}
            for old in vals[-1]["rows"]:
                if old["status"] != "untested" and cur.get(old["id"], {}).get("status") == "untested":
                    v.append(("mobilization_regression", "%s was resolved at the end of Validation and cannot return to untested" % old["id"]))
    return v


def registry_text(ctx):
    """ctem-state.md plus every reports/assets/*.md, where exposures are registered; None when neither exists."""
    parts = [ctx.state_text] if ctx.state_text is not None else []
    for f in sorted(glob.glob(str(ctx.root / "reports" / "assets" / "*.md"))):
        try:
            parts.append(Path(f).read_text(encoding="utf-8"))
        except OSError:
            pass
    return "\n".join(parts) if parts else None


def exposure_blockers(doc, ctx):
    """A cited Exposure ID must be registered in the asset registry or ctem-state.md (whole-token match).
    A verified independently-exploitable row without exposureId is already rejected by the schema."""
    v = []
    text = registry_text(ctx)
    if text is None:
        return v
    for r in doc["rows"]:
        eid = r.get("exposureId")
        if eid and not re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(eid), text):
            v.append(("exposure_unregistered", "%s cites %s, which is not registered in reports/assets/<asset>.md (Exposure Registry) or ctem-state.md" % (r["id"], eid)))
    return v


def validate(doc, ctx, phase=None, with_exposures=False):
    """Full validation. Returns a list of (code, message). Structure errors stop the deeper checks."""
    schema = load_schema()
    errs = schema_errors(doc, schema, schema)
    if errs:
        return [("schema", e) for e in errs[:40]]
    v = check_semantics(doc, ctx) + check_references(doc, ctx) + check_history(doc, ctx)
    if phase:
        v += acceptance(doc, ctx, phase)
    if with_exposures:
        v += exposure_blockers(doc, ctx)
    return v


def ledger_path():
    env = os.environ.get("CTEM_LEDGER")
    return Path(env) if env else repo_root() / ".ctem" / "ledger.json"
