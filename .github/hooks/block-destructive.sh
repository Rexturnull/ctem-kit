#!/usr/bin/env bash
# Copilot preToolUse hook: deny delete-type operations; the owner must run them by hand.
# Reads the hook payload (toolName, toolArgs) from stdin. Empty output = allow.
# Requires python3 (ships with macOS developer tools / most Linux distros).
exec python3 -c '
import sys, json, re

try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)

tool = str(data.get("toolName") or data.get("tool_name") or "")
args = data.get("toolArgs", data.get("tool_input"))
if isinstance(args, str):
    try:
        args = json.loads(args)
    except Exception:
        args = {"command": args}
if not isinstance(args, dict):
    args = {}

def deny(what):
    print(json.dumps({
        "permissionDecision": "deny",
        "permissionDecisionReason": "刪除類操作需要擁有者親自執行：" + what,
    }, ensure_ascii=False))
    sys.exit(0)

# Any dedicated file/resource deletion tool.
if re.search(r"(delete|remove|unlink|rmdir|trash)", tool, re.I) and tool.lower() not in ("bash", "powershell"):
    deny(tool)

if tool.lower() not in ("bash", "powershell"):
    sys.exit(0)

cmd = str(args.get("command") or args.get("cmd") or "")
if not cmd:
    sys.exit(0)

# Start of a command: line start, separators, subshell/backtick/brace, or an opening quote (sh -c "...").
S = r"(?:^|[;&|(`{\n\"\x27])\s*"
# Optional prefixes: VAR=x, sudo/env/command/nohup/time/exec/xargs (+ their flags), backslash-escape.
W = r"(?:(?:\w+=\S*|\\|(?:sudo|env|command|builtin|nohup|time|exec|xargs|nice|doas)(?:\s+-\S+)*)\s+)*"
P = S + W
SEG = r"[^;&|\n]*"
GIT = r"git(?:\s+(?:-[cC]\s+\S+|--\S+))*\s+"

rules = [
    P + r"(?:\S*/)?(?:rm|rmdir|unlink|shred|trash|trash-put)(?=\s|$|;|&|\|)",
    P + r"(?:remove-item|ri|del|erase|rd)(?=\s|$)",
    r"\bfind\b" + SEG + r"\s-delete\b",
    r"\bfind\b" + SEG + r"\s-(?:exec|execdir|ok|okdir)\s+(?:\S*/)?(?:rm|rmdir|unlink|shred)\b",
    P + GIT + r"rm\b",
    P + GIT + r"clean\b",
    P + GIT + r"branch\b" + SEG + r"\s(?:-[a-zA-Z]*[dD][a-zA-Z]*|--delete)(?=\s|$)",
    P + GIT + r"tag\b" + SEG + r"\s(?:-[a-zA-Z]*d[a-zA-Z]*|--delete)(?=\s|$)",
    P + GIT + r"stash\s+(?:drop|clear)\b",
    P + GIT + r"push\b" + SEG + r"\s(?:--delete|--force(?:-with-lease|-if-includes)?(?:=\S*)?|-[a-zA-Z]*[df][a-zA-Z]*|\+\S+|:\S+)(?=\s|$)",
    P + GIT + r"reset\b" + SEG + r"\s--hard\b",
    P + GIT + r"worktree\s+remove\b",
    P + r"gh\s+\S+\s+delete\b",
    P + r"gh\s+pr\s+close\b" + SEG + r"\s(?:--delete-branch|-d)(?=\s|$)",
    P + r"gh\s+api\b" + SEG + r"(?:-X\s*|--method[=\s]\s*)DELETE\b",
    P + r"curl\b" + SEG + r"(?:-X\s*|--request[=\s]\s*)DELETE\b",
]
for r in rules:
    if re.search(r, cmd, re.I if "remove-item" in r or "DELETE" in r else 0):
        deny(cmd)
sys.exit(0)
'
