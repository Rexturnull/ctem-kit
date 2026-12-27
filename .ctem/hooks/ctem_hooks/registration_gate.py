"""Registration gate: block moving on while validated findings are not registered as exposures.

TODO(feat/v13-skills): depends on the exposure ledger format. Planned behaviour:
  - on agentStop, compare confirmed findings (Validation phase output) with registered exposures;
  - when something is unregistered, return {"decision": "block", "reason": "<what to register>"};
  - stop_hook_active is true on the forced continuation: allow the stop after one retry and log
    a `gate_override` telemetry event instead of looping (the CLI also caps blocks at 8).
"""


def check_on_stop(payload):
    """Return {"decision": "block", "reason": ...} or None to let the agent stop."""
    return None
