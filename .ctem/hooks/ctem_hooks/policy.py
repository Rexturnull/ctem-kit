"""Decision engine: turns a preToolUse payload into allow / ask / deny."""
import json
import os

from . import explain, grants, paths, scope as scopemod, shellparse
from .common import current_phase
from .rules import Deny, Rules, classify, unwrap, _git_subcommand

WRITE_REDIRECTS = (">", ">>", "&>", "&>>", ">|")
PATH_WRITE_ALL = {"mkdir", "touch", "tee", "mv", "tar", "zip", "unzip", "gzip", "gunzip", "split", "sed"}
PATH_WRITE_LAST = {"cp", "install"}


class Decision(object):
    def __init__(self, action, reason="", level=None, cls=None, targets=None, command=None, granted_by=None, pending=None, touches_state=False):
        self.action = action
        self.reason = reason
        self.level = level
        self.cls = cls
        self.targets = targets
        self.command = command
        self.granted_by = granted_by
        self.pending = pending  # [(class, phase)] to register for batch consent
        self.touches_state = touches_state


def normalize_args(payload):
    args = payload.get("toolArgs")
    if args is None:
        args = payload.get("toolInput")
    if isinstance(args, str):
        try:
            parsed = json.loads(args)
            args = parsed if isinstance(parsed, (dict, list)) else args
        except ValueError:
            pass
    return args


def deny_tool_match(eff, rules):
    for rule in rules.data["deny_tool"]:
        if not (rule.startswith("shell(") and rule.endswith(")")):
            continue
        words = rule[6:-1].split()
        if not words or words[0] != eff.name:
            continue
        if len(words) == 1:
            return rule
        if eff.name == "git":
            sub, _ = _git_subcommand(eff.texts())
            if sub == words[1]:
                return rule
        else:
            rest = [t for t in eff.texts() if not t.startswith("-")]
            if rest[:len(words) - 1] == words[1:]:
                return rule
    return None


def decide(payload, rules=None, scope=None, scope_loader=None):
    rules = rules or Rules.load()
    tool = payload.get("toolName") or payload.get("tool_name") or ""
    args = normalize_args(payload)
    cwd = payload.get("cwd") or os.getcwd()
    try:
        if tool == "bash":
            return _decide_bash(args, cwd, rules, scope_loader or scopemod.Scope.load)
        return _decide_tool(tool, args, cwd, rules)
    except Deny as d:
        return Decision("deny", d.reason, d.level, d.cls)


def _decide_tool(tool, args, cwd, rules):
    t = rules.data["tools"]
    if tool in ("apply_patch",):
        text = args if isinstance(args, str) else (args or {}).get("patch") or (args or {}).get("input") or ""
        if not isinstance(text, str) or "*** " not in text:
            raise Deny("apply_patch payload could not be parsed", 4, "unparseable")
        plist = paths.patch_paths(text)
        if not plist:
            raise Deny("apply_patch without any file header", 4, "unparseable")
        return _check_edits(plist, cwd, rules)
    if tool in t["write"]:
        if not isinstance(args, dict):
            raise Deny("%s arguments could not be parsed" % tool, 4, "unparseable")
        p = args.get("path") or args.get("file_path") or args.get("filepath")
        if not p:
            raise Deny("%s without a file path" % tool, 4, "unparseable")
        return _check_edits([("Update", p)], cwd, rules)
    if tool in t["allow"]:
        if tool in t["path_read"] and isinstance(args, dict):
            vals = []
            for k in ("path", "paths", "file_path", "directory"):
                v = args.get(k)
                vals += v if isinstance(v, list) else ([v] if isinstance(v, str) else [])
            for v in vals:
                paths.check_read(v, cwd, rules)
        # task / ask_user arguments are free text from the model: never inspected for keywords.
        return Decision("allow", "read-only or orchestration tool", 0, "meta_tool")
    raise Deny("%s: %s" % (tool, t["deny_reason"]), 4, "unknown_tool")


def _check_edits(plist, cwd, rules):
    touches_state = False
    for op, p in plist:
        if op == "Delete":
            raise Deny("deleting files is not allowed (%s)" % p, 4, "destructive")
        resolved = paths.check_write(p, cwd, rules, "edit")
        if os.path.basename(resolved) == "ctem-state.md":
            touches_state = True
    return Decision("allow", "workspace file edit", 1, "local_write", touches_state=touches_state)


def _read_script(path, cwd):
    try:
        p = paths.resolve(path, cwd)
        if os.path.getsize(p) > 200000:
            return None
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def _nonflag(texts):
    return [t for t in texts if not t.startswith("-")]


def _decide_bash(args, cwd, rules, scope_loader):
    command = args.get("command") if isinstance(args, dict) else None
    if not isinstance(command, str) or not command.strip():
        raise Deny("bash call without a command string", 4, "unparseable")
    try:
        simples = shellparse.parse(command)
    except shellparse.ParseError as e:
        raise Deny("command could not be parsed safely (%s); split it into simple commands" % e, 4, "unparseable")
    if not simples:
        return Decision("allow", "empty command", 0, "read_only", command=command)

    cur = cwd
    effs = []
    verdicts = []
    for s in simples:
        for r in s.redirects:
            if r.op in WRITE_REDIRECTS:
                if r.target is None or r.target.dynamic:
                    raise Deny("redirect target is built dynamically and cannot be verified", 4, "unparseable")
                paths.check_write(r.target.text, cur, rules, "redirect")
            elif r.op in ("<",) and r.target is not None and not r.target.dynamic:
                paths.check_read(r.target.text, cur, rules)
        for e in unwrap(s, rules):
            if e.name == "cd":
                if s.nested or s.sep_before in ("||", "|", "|&", "&"):
                    raise Deny("cd inside a subshell, pipeline or conditional makes paths ambiguous", 4, "unparseable")
                if not e.args or e.args[0].dynamic or e.args[0].text == "-":
                    raise Deny("cd target must be a literal path", 4, "unparseable")
                cur = paths.resolve(e.args[0].text, cur)
                continue
            v = classify(e, rules, cur, _read_script)
            effs.append(e)
            verdicts.append(v)
            _check_paths(e, cur, rules)
            if e.via_xargs and v.network:
                raise Deny("xargs feeding a network tool cannot be checked against the scope lock", 4, "scope")

    deny_rule = None
    for e in effs:
        deny_rule = deny_tool_match(e, rules)
        if deny_rule:
            raise Deny("matches the backup deny list (%s)" % deny_rule, 4, "deny_tool")

    targets_desc = None
    net = [(e, v) for e, v in zip(effs, verdicts) if v.network]
    if net:
        sc = scope_loader()
        all_targets = []
        for e, v in net:
            tg = scopemod.extract(e, rules)
            why = scopemod.check(tg, sc, e.name)
            if why:
                raise Deny("scope guard: " + why, 4, "scope")
            all_targets.append(tg.describe())
        targets_desc = "; ".join(all_targets)

    if not verdicts:
        return Decision("allow", "no executable command", 0, "read_only", command=command)
    top = max(verdicts, key=lambda v: v.level)
    level = top.level
    if level <= 1:
        return Decision("allow", "level %d (%s)" % (level, top.cls), level, top.cls, targets_desc, command)

    fields, err = explain.parse_header(command)
    if err:
        raise Deny(explain.missing_reason(err), level, top.cls)
    phase = current_phase()
    l2 = sorted(set(v.cls for v in verdicts if v.level == 2))
    # A per-phase grant is meaningless without a readable phase (ctem-state.md missing or unset): ask every time.
    batchable = level == 2 and phase != "unknown"
    if batchable:
        owners = [grants.active(c, phase) for c in l2]
        if all(owners):
            return Decision("allow", "batch consent active for %s in %s" % (",".join(l2), phase), level, top.cls, targets_desc, command, granted_by=owners[0])
    text = explain.consent_text(level, top.cls if level == 3 else ",".join(l2), fields, command,
                                targets_desc or "（本機，無網路目標）", phase, batchable)
    return Decision("ask", text, level, top.cls, targets_desc, command, pending=[(c, phase) for c in l2] if batchable else None)


def _check_paths(e, cwd, rules):
    texts = e.texts()
    for k, w in enumerate(e.args):
        t = w.text
        if w.dynamic:
            continue
        val = t.split("=", 1)[1] if t.startswith("-") and "=" in t else t
        if val.startswith(("/", "~", ".")) or "/" in val:
            if "://" not in val:
                paths.check_read(val, cwd, rules)
    for k, t in enumerate(texts):
        if t in rules.data["output_flags"] and k + 1 < len(texts):
            if e.args[k + 1].dynamic:
                raise Deny("output path is built dynamically", 4, "unparseable")
            paths.check_write(texts[k + 1], cwd, rules, "output")
        elif t.startswith("--output=") or t.startswith("--output-file="):
            paths.check_write(t.split("=", 1)[1], cwd, rules, "output")
    nf = [w for w in e.args if not w.text.startswith("-")]
    targets = []
    if e.name in PATH_WRITE_ALL:
        targets = nf
        if e.name == "sed" and not any(x.startswith("-i") or x.startswith("--in-place") for x in texts):
            targets = []
    elif e.name in PATH_WRITE_LAST and nf:
        targets = nf[-1:]
    for w in targets:
        if w.dynamic:
            raise Deny("write target is built dynamically and cannot be verified", 4, "unparseable")
        paths.check_write(w.text, cwd, rules, e.name)


def touches_state_file(payload):
    """True when a completed tool call may have changed ctem-state.md (used by postToolUse)."""
    tool = payload.get("toolName") or ""
    args = normalize_args(payload)
    if tool == "apply_patch":
        text = args if isinstance(args, str) else (args or {}).get("patch") or (args or {}).get("input") or ""
        return any(os.path.basename(p) == "ctem-state.md" for _op, p in paths.patch_paths(text if isinstance(text, str) else ""))
    if isinstance(args, dict):
        if tool in ("create", "edit", "str_replace_editor"):
            return os.path.basename(str(args.get("path") or args.get("file_path") or "")) == "ctem-state.md"
        if tool == "bash":
            cmd = args.get("command") or ""
            return "ctem-state.md" in cmd and any(tok in cmd for tok in (">", "tee", "sed -i", "mv ", "cp "))
    return False
