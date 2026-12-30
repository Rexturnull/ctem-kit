"""Command classification: wrapper unwrapping and generic risk classes (levels 0-4)."""
import json
import os
import re

from . import shellparse
from .common import rules_path
from .shellparse import ParseError, Simple, Word


class Deny(Exception):
    """Raised for commands that must be denied outright."""

    def __init__(self, reason, level=4, cls="denied"):
        Exception.__init__(self, reason)
        self.reason = reason
        self.level = level
        self.cls = cls


class Rules(object):
    def __init__(self, data):
        self.data = data
        self.name_to_class = {}
        for cls, spec in data["commands"].items():
            for n in spec["names"]:
                self.name_to_class[n] = cls

    @classmethod
    def load(cls):
        with open(str(rules_path()), "r", encoding="utf-8") as f:
            return cls(json.load(f))

    def spec(self, cls):
        return self.data["commands"][cls]


class Eff(object):
    """An effective command after unwrapping env/xargs/bash -c and similar."""

    def __init__(self, name, args, origin, via_xargs=False, shell_c=False):
        self.name = name
        self.args = args  # list of Word
        self.origin = origin
        self.via_xargs = via_xargs
        self.shell_c = shell_c

    def texts(self):
        return [w.text for w in self.args]


class Verdict(object):
    def __init__(self, level, cls, network=False, note=None):
        self.level = level
        self.cls = cls
        self.network = network
        self.note = note


def resolve_name(word, rules):
    if word.dynamic:
        raise Deny("command name is built from a variable or substitution and cannot be verified", 4, "unparseable")
    t = word.text
    if "/" in t:
        d, base = os.path.split(t)
        if os.path.isabs(t) and d in rules.data["system_dirs"]:
            return base
        return t  # path-qualified: handled as a local script
    return t


def _skip_opts(args, value_flags=(), numeric_first=False):
    i = 0
    if numeric_first:
        while i < len(args) and args[i].text.startswith("-"):
            i += 2 if args[i].text in value_flags else 1
        if i < len(args) and re.match(r"^[0-9.]+[smhd]?$", args[i].text):
            i += 1
        return args[i:]
    while i < len(args):
        t = args[i].text
        if t == "--":
            i += 1
            break
        if t.startswith("-") and len(t) > 1:
            i += 2 if t in value_flags else 1
        else:
            break
    return args[i:]


def _inner(simple, argv_rest, **kw):
    s = Simple()
    s.argv = argv_rest
    s.redirects = simple.redirects
    s.sep_before = simple.sep_before
    s.piped_in = simple.piped_in
    s.nested = simple.nested
    s.heredoc_bodies = simple.heredoc_bodies
    return s


def unwrap(simple, rules, depth=0, via_xargs=False):
    """Return the list of Eff commands that `simple` really runs."""
    if depth > 4:
        raise Deny("wrapper nesting too deep", 4, "unparseable")
    if not simple.argv:
        for name, _w in simple.assigns:
            if name in rules.data["dangerous_env"]:
                raise Deny("assigning %s changes how commands resolve" % name, 4, "dangerous_env")
        return []
    for name, _w in simple.assigns:
        if name in rules.data["dangerous_env"]:
            raise Deny("assigning %s changes how commands resolve" % name, 4, "dangerous_env")
    name = resolve_name(simple.argv[0], rules)
    args = simple.argv[1:]

    if name in rules.data["shells"]:
        texts = [a.text for a in args]
        c_idx = None
        for k, t in enumerate(texts):
            if t.startswith("-") and not t.startswith("--") and "c" in t[1:]:
                c_idx = k
                break
        if c_idx is not None:
            if c_idx + 1 >= len(args):
                raise Deny("shell -c without a command string", 4, "unparseable")
            if args[c_idx + 1].dynamic:
                raise Deny("shell -c string is built dynamically and cannot be verified", 4, "unparseable")
            try:
                inner = shellparse.parse(args[c_idx + 1].text, depth + 1)
            except ParseError as e:
                raise Deny("unparseable nested shell string: %s" % e, 4, "unparseable")
            out = []
            for s in inner:
                s.nested = max(s.nested, 1)
                out.extend(unwrap(s, rules, depth + 1, via_xargs))
            return out
        if not args or simple.piped_in:
            raise Deny("shell reading commands from stdin cannot be verified", 4, "unparseable")
        return [Eff(name, args, simple)]

    if name in ("env",):
        rest = _skip_opts(args, value_flags=("-u", "-C", "-S"))
        while rest and shellparse.ASSIGN_RE.match(rest[0].text):
            if rest[0].text.split("=", 1)[0] in rules.data["dangerous_env"]:
                raise Deny("env assignment of a variable that changes command resolution", 4, "dangerous_env")
            rest = rest[1:]
        if not rest:
            return [Eff("env", [], simple)]  # prints the environment (may expose tokens): unclassified
        return unwrap(_inner(simple, rest), rules, depth + 1, via_xargs)
    if name == "command":
        if args and args[0].text in ("-v", "-V"):
            return [Eff("type", args[1:], simple)]
        rest = _skip_opts(args)
        return unwrap(_inner(simple, rest), rules, depth + 1, via_xargs) if rest else []
    if name in ("nohup", "time", "exec", "ionice"):
        rest = _skip_opts(args, value_flags=("-c", "-n", "-p"))
        return unwrap(_inner(simple, rest), rules, depth + 1, via_xargs) if rest else []
    if name in ("timeout",):
        rest = _skip_opts(args, value_flags=("-s", "-k"), numeric_first=True)
        return unwrap(_inner(simple, rest), rules, depth + 1, via_xargs) if rest else []
    if name in ("nice",):
        rest = _skip_opts(args, value_flags=("-n",))
        return unwrap(_inner(simple, rest), rules, depth + 1, via_xargs) if rest else []
    if name in ("watch",):
        rest = _skip_opts(args, value_flags=("-n", "-d"))
        return unwrap(_inner(simple, rest), rules, depth + 1, via_xargs) if rest else []
    if name in ("stdbuf",):
        rest = _skip_opts(args)
        return unwrap(_inner(simple, rest), rules, depth + 1, via_xargs) if rest else []
    if name == "xargs":
        rest = _skip_opts(args, value_flags=("-I", "-n", "-P", "-L", "-d", "-E", "-s", "-a"))
        if not rest:
            return [Eff("echo", [], simple, via_xargs=True)]
        return unwrap(_inner(simple, rest), rules, depth + 1, True)
    if name == "find":
        texts = [a.text for a in args]
        for bad in ("-delete", "-fprint", "-fprint0", "-fprintf", "-fls", "-ok", "-okdir"):
            if bad in texts:
                raise Deny("find %s is destructive or writes files" % bad, 4, "destructive")
        out = [Eff("find", args, simple)]
        for k, t in enumerate(texts):
            if t in ("-exec", "-execdir"):
                j = k + 1
                while j < len(texts) and texts[j] not in (";", "+"):
                    j += 1
                if j >= len(texts):
                    raise Deny("find -exec without terminator", 4, "unparseable")
                out.extend(unwrap(_inner(simple, args[k + 1:j]), rules, depth + 1, via_xargs))
        return out
    return [Eff(name, args, simple, via_xargs=via_xargs)]


def _git_subcommand(texts):
    i = 0
    while i < len(texts):
        t = texts[i]
        if t in ("-C", "-c", "--git-dir", "--work-tree", "--namespace"):
            i += 2
        elif t.startswith("-"):
            i += 1
        else:
            return t, texts[i + 1:]
    return None, []


def classify(eff, rules, cwd, read_text=None):
    """Classify one effective command into a Verdict. May raise Deny."""
    name = eff.name
    texts = eff.texts()
    data = rules.data

    if "/" in name:
        for pref in data["protected_exec_prefixes"]:
            norm = os.path.normpath(os.path.join(cwd, name))
            root_rel = os.path.relpath(norm, os.environ.get("CTEM_REPO_ROOT", cwd)) if os.path.isabs(norm) else norm
            if root_rel.startswith(pref):
                raise Deny("running operator-only scripts (%s) is not allowed for the agent" % pref, 4, "operator_only")
        return Verdict(3, "local_script", False, "path-qualified executable")

    if texts and len(texts) == 1 and texts[0] in ("--version", "-V", "--help", "version") and name not in ("rm", "dd"):
        if name in rules.name_to_class:
            return Verdict(0, "read_only", False, "version/help query")

    if name == "git":
        sub, subargs = _git_subcommand(texts)
        g = data["git"]
        if sub is None:
            return Verdict(0, "git_read", False)
        risky_flag = any(a in g["destructive_flags"] for a in subargs) and sub not in ("add", "commit", "restore", "switch", "checkout")
        if sub in g["destructive"] or risky_flag:
            raise Deny("destructive git operation (git %s)" % sub, 4, "destructive")
        if sub in ("branch", "tag", "remote", "config") and any(a in ("-d", "-D", "--delete", "add", "remove", "rm", "set-url", "--unset", "--add", "--global", "--system") for a in subargs):
            return Verdict(1, "git_write", False)
        if sub in g["read"]:
            return Verdict(0, "git_read", False)
        if sub in g["write"]:
            return Verdict(1, "git_write", False)
        if sub in g["network"]:
            return Verdict(3, "git_remote", False, "git " + sub)
        return Verdict(3, "unclassified", False, "git " + sub)

    cls = rules.name_to_class.get(name)
    if cls is None:
        return Verdict(3, "unclassified", False, "unknown command: " + name)
    spec = rules.spec(cls)
    level = spec["level"]
    network = bool(spec.get("network"))

    if level >= 4:
        raise Deny("%s commands (%s) are never allowed in a CTEM session" % (cls.replace("_", " "), name), 4, cls)

    if name == "ping" and "-f" in texts:
        raise Deny("ping flood is a denial-of-service technique", 4, "dos")

    if name == "nmap":
        n = data["nmap"]
        if any(t in n["target_file_flags"] or t.startswith("-iL") for t in texts):
            raise Deny("nmap target-list files (-iL) cannot be checked against the scope lock; pass targets explicitly", 4, "scope")
        scripts = []
        for k, t in enumerate(texts):
            if t == "--script" and k + 1 < len(texts):
                scripts.append(texts[k + 1])
            elif t.startswith("--script="):
                scripts.append(t.split("=", 1)[1])
        toks = []
        for s in scripts:
            toks += [x.strip().lstrip("+").lower() for x in re.split(r"[,\s]+", s) if x.strip()]
        joined = " ".join(toks)
        if any(d in joined for d in n["dos_script_tokens"]):
            raise Deny("nmap scripts in the DoS category are never allowed", 4, "dos")
        cats = set(n["attack_script_tokens"])
        if any(tk in cats or "*" in tk or "brute" in tk or "exploit" in tk or "fuzz" in tk for tk in toks):
            return Verdict(3, "attack_script", True, "intrusive nmap scripts")
        return Verdict(2, cls, True)

    if name in ("nuclei",):
        toks = [x.lower() for t in texts for x in re.split(r"[,\s]+", t)]
        if "dos" in toks or "denial-of-service" in toks:
            raise Deny("DoS templates are never allowed", 4, "dos")
        if any(x in toks for x in ("intrusive", "fuzz", "fuzzing", "brute-force", "bruteforce", "rce", "exploit", "sqli", "xss", "lfi")):
            return Verdict(3, "attack_template", True, "intrusive nuclei templates")
        return Verdict(2, cls, True)

    if name in ("curl", "wget"):
        w = data["curl_write_flags"]
        method = None
        for k, t in enumerate(texts):
            if t in ("-X", "--request", "--method") and k + 1 < len(texts):
                method = texts[k + 1].upper()
            elif t.startswith(("--request=", "--method=")):
                method = t.split("=", 1)[1].upper()
        if method in data["curl_write_methods"] or any(t in w or t.startswith(("--data", "--post-data", "--post-file", "--body-")) for t in texts):
            return Verdict(3, "network_write", True, "request that sends or changes data")
        return Verdict(2, cls, True)

    if name in ("sed",):
        if any(t == "-i" or t.startswith("-i") and not t.startswith("--") or t == "--in-place" or t.startswith("--in-place") for t in texts):
            return Verdict(1, "local_write", False, "sed -i")
        return Verdict(1, cls, False)
    if name in ("awk", "gawk"):
        prog = " ".join(texts)
        if "system(" in prog or re.search(r'\|\s*"', prog) or "getline" in prog and "|" in prog:
            return Verdict(3, "unclassified", False, "awk program runs commands")
        return Verdict(1, cls, False)

    if cls == "code_exec":
        ledger_cli = _ledger_cli_verdict(texts)
        if ledger_cli is not None:
            return ledger_cli
        return _classify_code(eff, rules, cwd, read_text, spec)

    if cls == "package_install":
        return Verdict(3, cls, False)

    return Verdict(level, cls, network)


LEDGER_CLI = "scripts/ctem-ledger.py"
# init only creates a missing ledger, archive only copies it; neither runs anything or touches the network.
LEDGER_SUBCOMMANDS = ("init", "scope", "add", "supersede", "update-status", "snapshot", "check", "render-md", "archive")


def _ledger_cli_verdict(texts):
    """The trusted ledger helper (protected from agent edits): writes are L1, accept-gap always needs the user.
    Anything unusual (interpreter flags, --ledger override, unknown subcommand) falls back to the generic scan."""
    if not texts or texts[0] != LEDGER_CLI or any(t.startswith("--ledger") for t in texts):
        return None
    sub = texts[1] if len(texts) > 1 else None
    if (sub in LEDGER_SUBCOMMANDS or sub == "accept-gap") and any(t in ("-h", "--help") for t in texts[2:]):
        return Verdict(1, "ledger_help", False, "prints usage only")
    if sub == "accept-gap":
        return Verdict(3, "ledger_accept_gap", False, "records a gap the user accepts")
    if sub in LEDGER_SUBCOMMANDS:
        return Verdict(1, "ledger_write", False, "ledger helper")
    return None


def _classify_code(eff, rules, cwd, read_text, spec):
    name = eff.name
    texts = eff.texts()
    data = rules.data
    flags = data["code_interp_flags"].get(name, [])
    code = None
    if texts and texts[0] in ("--version", "-V", "-v"):
        return Verdict(0, "read_only", False)
    for k, t in enumerate(texts):
        if t in flags and k + 1 < len(texts):
            if eff.args[k + 1].dynamic:
                return Verdict(3, "code_exec_risky", False, "inline code built dynamically")
            if t == "-m":
                if texts[k + 1] in ("json.tool",):
                    return Verdict(1, "code_exec", False, "json.tool")
                return Verdict(3, "script_file", False, "runs module " + texts[k + 1])
            code = texts[k + 1]
            break
    if code is None:
        bodies = eff.origin.heredoc_bodies
        script = next((t for t in texts if not t.startswith("-")), None)
        if bodies and not script:
            code = "\n".join(bodies)
        elif script:
            # Static scans of files are easy to evade, so running any script file always needs the user's consent.
            return Verdict(3, "script_file", False, "runs script file " + script)
        elif not texts:
            raise Deny("interpreter reading code from stdin cannot be verified", 4, "unparseable")
    if code is None:
        return Verdict(3, "code_exec_risky", False, "script could not be read for static scan")
    low = code.lower()
    hits = [p for p in data["code_risky_patterns"] if p.lower() in low]
    if hits:
        return Verdict(3, "code_exec_risky", False, "code uses: " + ", ".join(hits[:4]))
    return Verdict(1, "code_exec", False)
