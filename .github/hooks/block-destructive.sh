#!/usr/bin/env bash
# Copilot CLI preToolUse hook: ask the owner before deletion-type shell commands and tools.
# Reads the hook payload (toolName, toolArgs) on stdin; prints an "ask" decision
# or nothing (= allow). Non-interactive runs treat "ask" as deny. Requires only python3.
IFS= read -r -d '' PY <<'PYEOF' || true
import json, os, re, shlex, sys

DELETE_CMDS = {"rm", "rmdir", "unlink", "shred", "trash", "del", "erase", "rd",
               "remove-item", "ri"}
WRAPPERS = {"sudo", "doas", "command", "env", "nohup", "time", "exec", "builtin",
            "nice", "xargs", "stdbuf", "caffeinate", "then", "do", "else", "!"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish", "eval"}
RM_LIKE = DELETE_CMDS | {"rm"}


def short_flags(tok):
    return tok.startswith("-") and not tok.startswith("--") and tok[1:]


def check_git(args):
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"):
            i += 2
        elif a.startswith("-"):
            i += 1
        else:
            break
    if i >= len(args):
        return False
    sub, rest = args[i], args[i + 1:]
    if sub in ("rm", "clean"):
        return True
    if sub == "branch":
        return any(a in ("--delete",) or (short_flags(a) and re.search(r"[dD]", a[1:]))
                   for a in rest)
    if sub == "tag":
        return any(a == "--delete" or (short_flags(a) and "d" in a[1:]) for a in rest)
    if sub == "push":
        for a in rest:
            if a in ("--delete", "--force", "--mirror", "--prune") or \
               a.startswith(("--force-with-lease", "--force-if-includes")):
                return True
            if short_flags(a) and re.search(r"[fd]", a[1:]):
                return True
            if a.startswith(":") or (a.startswith("+") and len(a) > 1):
                return True
            if re.match(r"^[^:\s]+\s*$", a) is None and re.search(r"\s:", a):
                return True
        return False
    if sub == "reset":
        return "--hard" in rest
    if sub == "worktree":
        return bool(rest) and rest[0] in ("remove", "prune")
    if sub == "stash":
        return bool(rest) and rest[0] in ("drop", "clear")
    return False


def check_gh(args):
    words = [a for a in args if not a.startswith("-")]
    if len(words) >= 2 and words[1] in ("delete", "remove"):
        return True
    if words[:2] == ["pr", "close"] or words[:2] == ["pr", "merge"]:
        if any(a in ("--delete-branch", "-d") for a in args):
            return True
    if words[:1] == ["api"]:
        for i, a in enumerate(args):
            if a in ("-X", "--method") and i + 1 < len(args) and args[i + 1].upper() == "DELETE":
                return True
            if re.match(r"^(-X|--method=)DELETE$", a, re.I):
                return True
    return False


def check_curl(args):
    for i, a in enumerate(args):
        if a in ("-X", "--request") and i + 1 < len(args) and args[i + 1].upper() == "DELETE":
            return True
        if re.match(r"^(-X|--request=)DELETE$", a, re.I):
            return True
    return False


def check_find(args):
    for i, a in enumerate(args):
        if a == "-delete":
            return True
        if a in ("-exec", "-execdir", "-ok", "-okdir") and i + 1 < len(args):
            if os.path.basename(args[i + 1].lstrip("\\")).lower() in RM_LIKE:
                return True
    return False


def check_tokens(toks):
    while toks and (re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", toks[0]) or
                    toks[0].lower() in WRAPPERS or
                    (toks[0].startswith("-") and len(toks) > 1)):
        toks = toks[1:]
    if not toks:
        return False
    name = os.path.basename(toks[0].lstrip("\\")).lower()
    args = toks[1:]
    if name in DELETE_CMDS:
        return True
    if name == "git":
        return check_git(args)
    if name == "gh":
        return check_gh(args)
    if name in ("curl", "wget", "http", "https"):
        return check_curl(args) or any(a.upper() == "--METHOD=DELETE" for a in args)
    if name == "find":
        return check_find(args)
    if name in SHELLS:
        for i, a in enumerate(args):
            if a in ("-c", "-lc", "-ic", "-cl") and i + 1 < len(args):
                return check(args[i + 1])
        if name == "eval":
            return check(" ".join(args))
    return False


def check(cmd, depth=0):
    if depth > 5:
        return False
    # Nested substitutions: $(...) and `...`
    subs = re.findall(r"\$\(([^()]*)\)", cmd) + re.findall(r"`([^`]*)`", cmd)
    if any(check(s, depth + 1) for s in subs):
        return True
    for line in cmd.split("\n"):
        try:
            lex = shlex.shlex(line, posix=True, punctuation_chars=True)
            lex.whitespace_split = True
            lex.commenters = ""
            toks = list(lex)
        except ValueError:
            toks = line.split()
        seg = []
        for t in toks + [";"]:
            if t and set(t) <= set(";&|()"):
                if seg and check_tokens(seg):
                    return True
                seg = []
            else:
                seg.append(t)
    return False


def main():
    try:
        data = json.load(sys.stdin)
        name = data.get("toolName") or data.get("tool_name") or ""
        args = data.get("toolArgs", data.get("tool_input"))
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = {"command": args}
        if not isinstance(args, dict):
            args = {}
        low = name.lower()
        if low in ("bash", "powershell", "shell", "run_in_terminal"):
            cmd = args.get("command") or args.get("cmd") or ""
            hit = check(cmd)
            label = cmd
        elif re.search(r"(delete|remove|rmdir|unlink)", low):
            hit = True
            label = name
        else:
            return
        if hit:
            print(json.dumps({
                "permissionDecision": "ask",
                "permissionDecisionReason": "刪除類操作需要擁有者同意：" + label,
            }, ensure_ascii=False))
    except Exception:
        return


main()
PYEOF
exec python3 -c "$PY"
