"""JSONL telemetry with flock-protected appends and a small locked JSON state store."""
import fcntl
import json
import os
import time

from .common import assessment_session_id, now_iso, run_dir

LOCK_WAIT_SECONDS = 1.0
CTEM_SESSION_FIELD = "ctemSessionId"


class TelemetryError(Exception):
    pass


class _Locked:
    def __init__(self, path, wait=LOCK_WAIT_SECONDS):
        self.lock_path = str(path) + ".lock"
        self.wait = wait
        self.fd = None

    def __enter__(self):
        self.fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        deadline = time.time() + self.wait
        while True:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError:
                if time.time() >= deadline:
                    os.close(self.fd)
                    raise TelemetryError("lock timeout: " + self.lock_path)
                time.sleep(0.01)

    def __exit__(self, *exc):
        try:
            fcntl.flock(self.fd, fcntl.LOCK_UN)
        finally:
            os.close(self.fd)


def telemetry_path():
    return run_dir() / "telemetry.jsonl"


def log(event, **fields):
    """Append one record. Raises TelemetryError so callers can fail closed."""
    rec = {"schema": 1, "ts": now_iso(), "epochMs": int(time.time() * 1000), "event": event, "pid": os.getpid()}
    rec.update({k: v for k, v in fields.items() if v is not None})
    # The assessment Session ID binds the record to one CTEM session, so a later run can tell this session's past consent
    # decisions (audit evidence) from another session's. It never authorizes anything: grants stay in this run's grants.json.
    sid = assessment_session_id()
    if sid:
        rec[CTEM_SESSION_FIELD] = sid
    line = json.dumps(rec, ensure_ascii=False, sort_keys=False) + "\n"
    path = telemetry_path()
    try:
        with _Locked(path):
            with open(str(path), "a", encoding="utf-8") as f:
                f.write(line)
                f.flush()
                os.fsync(f.fileno())
    except OSError as e:
        raise TelemetryError(str(e))
    return rec


def update_state(name, fn):
    """Read-modify-write run_dir()/<name>.json under flock. fn(dict) mutates and may return a value."""
    path = run_dir() / (name + ".json")
    try:
        with _Locked(path):
            try:
                with open(str(path), "r", encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                data = {}
            result = fn(data)
            tmp = str(path) + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, str(path))
            return result
    except OSError as e:
        raise TelemetryError(str(e))


def read_state(name):
    path = run_dir() / (name + ".json")
    try:
        with open(str(path), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def next_turn(is_subagent):
    """Count a user turn. Continuations forced by agentStop and subagent prompts do not count."""
    def fn(st):
        if is_subagent:
            return {"turn": st.get("turn", 0), "counted": False, "why": "subagent"}
        if st.pop("continuation_pending", False):
            return {"turn": st.get("turn", 0), "counted": False, "why": "stop-continuation"}
        st["turn"] = st.get("turn", 0) + 1
        return {"turn": st["turn"], "counted": True, "why": "user"}
    return update_state("counters", fn)


def current_turn():
    return read_state("counters").get("turn", 0)
