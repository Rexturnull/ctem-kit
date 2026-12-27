"""Scope guard: extract network targets from a command and check them against .ctem/scope.lock.json."""
import ipaddress
import json
import re

from .common import scope_lock_path
from .rules import Deny

IPV4_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:\.\d{1,3}){3})(?:/(\d{1,2}))?(?![\w])")
URL_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*)://(?:[^/@\s]*@)?(\[[0-9a-fA-F:]+\]|[^/:\s?#]+)(?::(\d+))?")
HOSTPORT_RE = re.compile(r"^([A-Za-z0-9.-]+):(\d{1,5})$")
HOSTNAME_RE = re.compile(r"^(?=.{1,253}$)([A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")
RANGE_RE = re.compile(r"^(\d{1,3}(?:\.\d{1,3}){2})\.(\d{1,3})-(\d{1,3})$")
DEFAULT_PORTS = {"http": 80, "https": 443, "ftp": 21, "ssh": 22, "smb": 445, "telnet": 23, "mysql": 3306, "postgres": 5432, "rdp": 3389, "ldap": 389}


class Scope(object):
    def __init__(self, data):
        if data.get("version") != 1:
            raise ValueError("scope.lock.json: unsupported version")
        self.networks = []
        self.hosts = []
        for t in data.get("targets", []):
            t = str(t).strip().lower()
            try:
                self.networks.append(ipaddress.ip_network(t, strict=False))
            except ValueError:
                if not HOSTNAME_RE.match(t.lstrip("*.")):
                    raise ValueError("scope.lock.json: bad target " + t)
                self.hosts.append(t)
        if not self.networks and not self.hosts:
            raise ValueError("scope.lock.json: no targets")
        ports = data.get("ports", "*")
        self.any_port = ports == "*"
        self.ports = set()
        if not self.any_port:
            for p in ports:
                s = str(p)
                if "-" in s:
                    a, b = s.split("-", 1)
                    self.ports.update(range(int(a), int(b) + 1))
                else:
                    self.ports.add(int(s))

    @classmethod
    def load(cls):
        p = scope_lock_path()
        if not p.exists():
            return None
        with open(str(p), "r", encoding="utf-8") as f:
            return cls(json.load(f))

    def host_ok(self, host):
        host = host.lower().strip("[]")
        try:
            ip = ipaddress.ip_address(host)
            return any(ip in n for n in self.networks)
        except ValueError:
            pass
        for h in self.hosts:
            if h == host or (h.startswith("*.") and host.endswith(h[1:])):
                return True
        return False

    def net_ok(self, net):
        return any(net.version == n.version and net.subnet_of(n) for n in self.networks)

    def port_ok(self, port):
        return self.any_port or port in self.ports


def parse_port_spec(spec):
    """Return a set of ints, or None for 'all ports'."""
    ports = set()
    for part in spec.split(","):
        part = part.strip()
        part = re.sub(r"^[TUSts]:", "", part)
        if part in ("", "-"):
            return None
        if "-" in part:
            a, b = part.split("-", 1)
            a = int(a) if a else 1
            b = int(b) if b else 65535
            if b - a > 65535:
                return None
            ports.update(range(a, b + 1))
        else:
            ports.add(int(part))
    return ports


class Targets(object):
    def __init__(self):
        self.hosts = []  # str hosts or IPs
        self.networks = []
        self.ports = []  # explicit ports seen
        self.all_ports = False
        self.unresolved = []

    def describe(self):
        items = [str(n) for n in self.networks] + self.hosts
        return ", ".join(items) if items else "(none)"


def _is_filename(tok, rules):
    ext = tok.rsplit(".", 1)[-1].lower() if "." in tok else ""
    return ext in rules.data["file_ext_not_host"]


def extract(eff, rules):
    """Collect network targets from a network-class command. Raises Deny when targets cannot be verified."""
    t = Targets()
    texts = eff.texts()
    skip_flags = set(rules.data["skip_target_flags"]) | set(rules.data["nmap"]["value_flags"] if eff.name == "nmap" else [])
    skip_next = False
    nmap_ports = None
    for k, w in enumerate(eff.args):
        tok = w.text
        if skip_next:
            skip_next = False
            if eff.name == "nmap" and texts[k - 1] == "-p":
                nmap_ports = tok
            continue
        if w.dynamic:
            raise Deny("target argument '%s' is built dynamically and cannot be checked against the scope lock" % tok, 4, "scope")
        if tok in skip_flags:
            skip_next = True
            if eff.name == "nmap" and tok == "-p":
                pass
            continue
        if eff.name == "nmap":
            if tok.startswith("-p") and len(tok) > 2 and not tok.startswith("-pa") and not tok.startswith("-pn") and not tok.startswith("-ps") and not tok.startswith("-pu") and not tok.startswith("-py"):
                nmap_ports = tok[2:]
                continue
            if tok == "-F" or tok.startswith("--top-ports"):
                t.all_ports = True if nmap_ports is None else t.all_ports
        if tok.startswith("-") and "=" in tok:
            tok = tok.split("=", 1)[1]
        elif tok.startswith("-"):
            continue
        _collect(tok, t, rules)
    if eff.name == "nmap":
        if nmap_ports is not None:
            ps = parse_port_spec(nmap_ports)
            if ps is None:
                t.all_ports = True
            else:
                t.ports.extend(sorted(ps))
                t.all_ports = False
        elif not any(x in texts for x in ("-sn", "-sL")):
            t.all_ports = True  # nmap default scans the top 1000 ports
    if not t.hosts and not t.networks:
        if eff.name in ("nmap", "masscan", "rustscan", "naabu"):
            raise Deny("no scan target found in the command", 4, "scope")
        raise Deny("network command without a recognizable target; add the in-scope target explicitly", 4, "scope")
    return t


def _collect(tok, t, rules):
    found = False
    for m in URL_RE.finditer(tok):
        found = True
        scheme, host, port = m.group(1).lower(), m.group(2), m.group(3)
        t.hosts.append(host.strip("[]"))
        p = int(port) if port else DEFAULT_PORTS.get(scheme)
        if p:
            t.ports.append(p)
    if found:
        return
    for m in IPV4_RE.finditer(tok):
        found = True
        ip, pref = m.group(1), m.group(2)
        try:
            if pref is not None:
                t.networks.append(ipaddress.ip_network("%s/%s" % (ip, pref), strict=False))
            else:
                t.hosts.append(str(ipaddress.ip_address(ip)))
        except ValueError:
            raise Deny("malformed IP address '%s'" % ip, 4, "scope")
    r = RANGE_RE.match(tok)
    if r:
        base = r.group(1)
        lo, hi = int(r.group(2)), int(r.group(3))
        if hi < lo or hi > 255:
            raise Deny("malformed IP range '%s'" % tok, 4, "scope")
        for last in range(lo, hi + 1):
            t.hosts.append("%s.%d" % (base, last))
        return
    if found:
        return
    hp = HOSTPORT_RE.match(tok)
    if hp and not _is_filename(hp.group(1), rules):
        t.hosts.append(hp.group(1).lower())
        t.ports.append(int(hp.group(2)))
        return
    if tok == "localhost":
        t.hosts.append("localhost")
        return
    if "." in tok and HOSTNAME_RE.match(tok) and not _is_filename(tok, rules) and not re.match(r"^\d+(\.\d+)*$", tok):
        t.hosts.append(tok.lower())


def check(targets, scope, tool_name):
    """Return None when everything is inside scope, otherwise a deny reason."""
    if scope is None:
        return "no .ctem/scope.lock.json: the operator must lock the Scoping targets before network commands can run"
    for n in targets.networks:
        if not scope.net_ok(n):
            return "network %s is outside the locked scope" % n
    for h in targets.hosts:
        if not scope.host_ok(h):
            return "target %s is outside the locked scope" % h
    if not scope.any_port:
        if targets.all_ports:
            return "%s would touch ports beyond the locked port list; pass an explicit -p within scope" % tool_name
        for p in targets.ports:
            if not scope.port_ok(p):
                return "port %d is outside the locked port list" % p
    return None
