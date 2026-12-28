---
description: "CTEM hook guardrail rules for shell commands in Copilot CLI. Use when: running scans, probes, attack or validation commands, or any command not purely read-only."
applyTo: "**"
---

# CTEM-EXPLAIN header for shell commands

Hooks review every shell command before it runs. Scan, probe, attack and unclassified commands need a plain-language header at the very top of the command, written for a reader who is not a security specialist:

```
# CTEM-EXPLAIN
# WHAT: what this command does, in one sentence
# WHY: why it is needed at this point of the assessment
# RISK: what could go wrong or be disturbed on the target
# EXPECT: what result you expect and how it will be used
nmap -sV -p 22,80 <target>
```

- Every field needs a real sentence (at least 8 characters, no placeholders such as TODO). A missing or empty header is denied.
- The header is shown to the human in the consent prompt, so avoid jargon and acronyms.
- Read-only and local-processing commands (ls, cat, grep, jq, ...) need no header.
- One command per call: no loops, `eval`, pipes into a shell, or command substitution on targets. Use literal targets that are inside the locked scope (`.ctem/scope.lock.json`); out-of-scope targets are denied.
- Destructive or denial-of-service commands are always denied. Do not retry them; choose another approach or report the limitation.
- Do not edit hook, scope-lock, agent or launcher files; they are protected.
