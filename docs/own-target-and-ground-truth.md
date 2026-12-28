# Bring your own target and your own ground truth

ctem-kit ships no target, no scan results and no answer key. If you want to measure how well a CTEM session performs, you
supply both yourself and keep them away from the agent.

## 1. Your target

- Use a machine you own or are explicitly authorised to test, on an isolated lab network (for example a host-only network between
  your Kali VM and the target VM). Take a snapshot of the target and restore it before every session.
- Write down the hosts and ports you allow, then lock them: `scripts/ctem-scope-lock.py --target <ip> --ports <list>`
  (see `docs/kali-setup.md`). Every network command is checked against the lock.

## 2. Your ground truth

A ground truth is your own list of the weaknesses you know the target has. The format is up to your scoring code; the kit does
not read it. Keep it:

- **out of the working tree the agent runs in.** The agent can read anything in its working directory and, through
  interpreters (`python3 -c`, `git show`, `grep -r`), anything its user account can read. The path guard in
  `.ctem/hooks` blocks the common direct reads (`cat`, `view`, `grep` on paths matching `ground_truth`, `ground-truth`,
  and globs you add with `CTEM_SENSITIVE_READ_EXTRA`), but it is a best-effort guard, not a sandbox.
- **off the machine that runs the agent if you can.** Score on another machine: copy the finished run folder (ledger and
  telemetry) there and score it against the answer key.
- **in a separate repository** from the framework, so the framework can be cloned, tagged and shared without it.

## 3. Reproducibility

Record, for each run: the ctem-kit version (git tag or commit), the Copilot CLI version, the model id and reasoning effort
(`CTEM_MODEL`, `CTEM_EFFORT`; the launcher writes them to the telemetry `session_header`), the scope lock, and the target
snapshot id. Pin the framework by tag in your own repository (a git submodule at that tag is the simplest way).
