"""State-file validation after writes to ctem-state.md (postToolUse additionalContext).

TODO(feat/v13-skills): the ledger format is being defined on that branch. Once it is final:
  1. parse the changed sections of ctem-state.md (phase table, summaries, exposure ledger);
  2. check required fields and formats against that spec;
  3. return a short, actionable message listing every missing or malformed field.
Until then this is a no-op so the hook pipeline can be wired and tested end to end.
"""


def validate_after_write(payload, touched_state_file):
    """Return additionalContext text for the agent, or None when the state file is valid."""
    return None
