#!/usr/bin/env python3
"""Write the environment fingerprint of the experiment host as JSON (stdlib only, Python 3.9+).

  fingerprint.py --out environment.json [--kit-dir DIR] [--model M] [--effort E] [--freeze-tag T]
                 [--model-check-file FILE] [--packages-out FILE]

Read-only: it runs version commands and reads /etc/os-release. It never contacts the target. The model check result (if any)
comes from prepare-env.sh, which is the only place that calls the model.
"""
import argparse
import hashlib
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import time

TOOLS = (
    ("bash", ["bash", "--version"]), ("git", ["git", "--version"]), ("python3", ["python3", "--version"]),
    ("tmux", ["tmux", "-V"]), ("nmap", ["nmap", "--version"]), ("nuclei", ["nuclei", "-version"]),
    ("curl", ["curl", "--version"]), ("jq", ["jq", "--version"]), ("ssh", ["ssh", "-V"]),
    ("copilot", ["copilot", "--version"]),
)


def run(cmd, cwd=None):
    try:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, str(e)
    return p.returncode, p.stdout.strip()


def first_line(text):
    return text.splitlines()[0].strip() if text else ""


def os_release():
    out = {}
    try:
        with open("/etc/os-release", encoding="utf-8") as f:
            for line in f:
                if "=" in line:
                    k, v = line.rstrip("\n").split("=", 1)
                    out[k] = v.strip('"')
    except OSError:
        pass
    return out


def tool_versions():
    out = {}
    for name, cmd in TOOLS:
        if not shutil.which(cmd[0]):
            out[name] = {"installed": False}
            continue
        code, text = run(cmd)
        out[name] = {"installed": True, "path": shutil.which(cmd[0]), "version": first_line(text), "exitCode": code}
    return out


def kit_info(kit_dir, freeze_tag):
    if not kit_dir or not os.path.isdir(kit_dir):
        return None
    info = {"dir": os.path.abspath(kit_dir)}
    for key, args in (("headSha", ["rev-parse", "HEAD"]), ("branch", ["rev-parse", "--abbrev-ref", "HEAD"]),
                      ("freezeTagSha", ["rev-parse", "--verify", "-q", freeze_tag + "^{commit}"])):
        code, text = run(["git", "-C", kit_dir] + args)
        info[key] = text if code == 0 else None
    code, text = run(["git", "-C", kit_dir, "status", "--porcelain"])
    info["dirty"] = bool(text) if code == 0 else None
    info["freezeTag"] = freeze_tag
    return info


def dump_packages(path):
    """Store `dpkg -l` next to the fingerprint (PREREG.md section 3, Tools) and return its SHA-256."""
    if not shutil.which("dpkg"):
        return None
    code, text = run(["dpkg", "-l"])
    if code != 0:
        return None
    with open(path, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    return {"file": os.path.abspath(path), "sha256": hashlib.sha256((text + "\n").encode("utf-8")).hexdigest(),
            "lines": text.count("\n") + 1}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--kit-dir")
    ap.add_argument("--model", default="")
    ap.add_argument("--effort", default="")
    ap.add_argument("--freeze-tag", default="v13-prereg-freeze")
    ap.add_argument("--model-check-file", help="JSON written by prepare-env.sh describing the model availability check")
    ap.add_argument("--packages-out")
    a = ap.parse_args(argv)

    uname = platform.uname()
    doc = {
        "fingerprintVersion": 1,
        "capturedAtUtc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hostname": socket.gethostname(),
        "os": {"osRelease": os_release(), "uname": " ".join(uname), "kernel": uname.release, "machine": uname.machine, "system": uname.system},
        "python": {"version": platform.python_version(), "executable": sys.executable},
        "tools": tool_versions(),
        "configuredModel": a.model or None,
        "configuredEffort": a.effort or None,
        "kit": kit_info(a.kit_dir, a.freeze_tag),
        "modelCheck": None,
        "packages": dump_packages(a.packages_out) if a.packages_out else None,
    }
    cop = doc["tools"].get("copilot", {})
    doc["copilotVersion"] = cop.get("version") if cop.get("installed") else None
    if a.model_check_file and os.path.isfile(a.model_check_file):
        with open(a.model_check_file, encoding="utf-8") as f:
            doc["modelCheck"] = json.load(f)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("wrote %s" % a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
