# CTEM workspace

This folder is a dedicated CTEM workspace created by ctem-kit (`scripts/ctem-init-workspace.py`). The hooks in
`.github/hooks/ctem.json` review every tool call an agent makes here, in any chat mode that can run tools.

- Start CTEM work with the `ctem-flow` agent or `/ctem-flow`; the CTEM rules (including the reply language) live in those
  files and in the `ctem-*` skills, not here.
- Do not put other projects in this folder: their chats would be reviewed by the same hooks.
