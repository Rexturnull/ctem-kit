# Kali Linux (arm64) setup for ctem-kit v1.3 (optional)

This page is one optional environment, not a requirement: ctem-kit runs on any Linux or macOS host with Python 3.9+ and
the Copilot CLI (see [getting-started.md](getting-started.md)). Use it when you want Copilot CLI and the scanners on a Kali VM.

Copilot CLI runs on the same Kali VM as the scanners (nmap, nuclei). This page was written from the documentation and
checked on macOS only; run `--selfcheck` on the VM before the first session.

> **Only sessions started with `scripts/ctem-copilot.sh` are guarded.** The hooks do nothing unless the launcher set
> `CTEM_HOOKS=1`. A `copilot` started any other way has no scope guard, no consent text and no telemetry, and is
> unguarded.

## 1. Prerequisites

```bash
python3 --version          # must be 3.9 or newer (Kali ships 3.11+)
git --version
```

`flock` the binary is not needed: the hooks use Python's `fcntl`. No Homebrew paths are assumed.

## 2. Install Copilot CLI (Linux arm64) and pin the version

Official install script (works on Linux arm64 and x86-64; installs to `~/.local/bin` for a normal user):

```bash
curl -fsSL https://gh.io/copilot-install | VERSION="v1.0.129" bash
export PATH="$HOME/.local/bin:$PATH"     # add to ~/.zshrc or ~/.bashrc
copilot --version
```

Alternative with npm (needs Node.js): `npm install -g @github/copilot@1.0.129`.

Pin the version you use and write it down: the launcher records `copilot --version` in the telemetry
`session_header`. Use the same version for every session. Sources: <https://github.com/github/copilot-cli#installation>.

## 3. Disable auto-update

The launcher always passes `--no-auto-update`, so the pinned version stays. Do not run `copilot update` during an assessment.
Upgrading is a deliberate step: change the pinned `VERSION`, re-run the fault-injection tests, record the new version.

## 4. Log in

Run `copilot` once outside the launcher and use `/login` (or set a fine-grained PAT with "Copilot Requests" in
`GH_TOKEN`). The launcher uses an isolated `COPILOT_HOME`, so if you log in with `/login` there, do it from inside
a launcher session once. A PAT in `GH_TOKEN` works without that.

## 5. Model and reasoning effort

The launcher defaults to GPT-5.4 at medium reasoning effort and pins both:

- `--model "$CTEM_MODEL"` (default `gpt-5.4`) and `--reasoning-effort "$CTEM_EFFORT"` (default `medium`);
- the same values are written to the isolated `config.json` (`model`, `effortLevel`);
- it refuses to start if the effort is not one of `none|minimal|low|medium|high|xhigh|max`, or if this `copilot` build has no
  `--reasoning-effort` flag. It also refuses `--model`, `--reasoning-effort` and `--effort` as extra arguments.

Check that the model id exists for your account: `copilot -p "ok" --model gpt-5.4 --reasoning-effort medium` should not
report `Model "gpt-5.4" is not available`. If the id differs, set `CTEM_MODEL` to the id shown by `/model`.
The CLI only warns (and uses the model default) when a model does not support the requested effort; confirm
the effort in the `/model` picker or session header at the start of the run.

## 6. Trusted folder

Repo hooks (`.github/hooks/ctem.json`) load only for trusted folders. The launcher creates a per-run isolated
`COPILOT_HOME` (`.ctem/telemetry/<run>/copilot-home`) whose `config.json` trusts only this repository, so you do not have to
change your personal Copilot settings. Never set `COPILOT_ALLOW_ALL`, `--allow-all`, or `--yolo`; the launcher refuses them.

## 7. Scope lock

Lock the targets confirmed in Scoping (operator step; the agent cannot run or edit this):

```bash
scripts/ctem-scope-lock.py --target 192.168.56.0/24 --target lab.example.test --ports 22,80,443,8000-8100
cat .ctem/scope.lock.json
```

Every network command is checked against this file; targets or ports outside it are denied. Without it the launcher
refuses to start.

## 8. Selfcheck and start

```bash
CTEM_HOOKS=1 CTEM_RUN_DIR=/tmp/ctem-selfcheck CTEM_MODEL=gpt-5.4 CTEM_EFFORT=medium \
  python3 .ctem/hooks/ctem_hook.py --selfcheck --require-scope
python3 tests/hooks/test_fault_injection.py     # 32 synthetic scenarios, no network
scripts/ctem-copilot.sh                         # interactive; preflight runs again inside
```

`--selfcheck` verifies `CTEM_HOOKS=1`, the pinned model and effort, python version, rules, writable telemetry, the scope lock, the hook
config and sample decisions. The telemetry lands in `.ctem/telemetry/<run>/telemetry.jsonl`; the launcher merges it with the
CLI's `events.jsonl` when the session ends.

## 9. Known Linux notes (untested on the VM)

- Run as a normal user. As root the read-only-directory fault test is skipped and `chmod a-w` hardening does not stop writes.
- `nmap` SYN scans (`-sS`) and OS detection need raw sockets (root or capabilities); the hooks do not change this, and
  `sudo` is denied by design. Use TCP connect scans (`-sT`) or grant capabilities to the nmap binary yourself.
- Hook latency on a small VM may be higher than on a laptop: if `hook_timeout` events appear in the telemetry, raise
  `CTEM_HOOK_BUDGET` (default 3 s) but keep it below the 5 s `timeoutSec` in `.github/hooks/ctem.json`.
