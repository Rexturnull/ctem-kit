# Bring your own target and your own answer key

ctem-kit ships no target, no scan results and no answer key. If you want to measure how well a CTEM session performs, you
supply both yourself and keep them away from the agent.

## Your target

- Use a machine you own or are explicitly authorised to test, on an isolated lab network. Snapshot it and restore it before every session.
- Lock the hosts and ports you allow: `scripts/ctem-scope-lock.py --target <ip> --ports <list>`. Every network command is checked against the lock.

## Your answer key (ground truth)

A list of the weaknesses you know the target has. The format is up to your scoring code; the kit does not read it. Keep it:

- **out of the working tree the agent runs in.** The path guard in `.ctem/hooks` blocks direct reads (`cat`, `view`, `grep`) of paths
  matching `ground_truth` or `ground-truth`, plus any globs you add with `CTEM_SENSITIVE_READ_EXTRA` (`:`-separated, for example
  `CTEM_SENSITIVE_READ_EXTRA='**/my-answers/**'`). It is a best-effort guard, not a sandbox: interpreters can still read anything the user account can.
- **off the machine that runs the agent if you can.** Copy the finished run folder (ledger and telemetry) elsewhere and score it there.
- **in a separate repository**, so the framework can be cloned and shared without it.

## Reproducibility

Record per run: the ctem-kit commit or tag, the Copilot CLI version, the model and reasoning effort (`CTEM_MODEL`, `CTEM_EFFORT`;
the launcher writes them to the telemetry `session_header`), the scope lock, and the target snapshot id.
