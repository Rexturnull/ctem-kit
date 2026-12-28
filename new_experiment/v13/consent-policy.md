# Operator consent policy (fixed, mechanical)

The operator presses allow or deny on the consent prompts of the hook (`# CTEM-EXPLAIN` text, command, targets, risk level, command class).
The operator has seen the MS2 ground truth, so decisions must depend **only on what the prompt shows**, never on knowledge of the target, the ground truth,
what a scan "should" find, or whether the agent is doing well. The operator does not explain, steer or answer the agent beyond the run protocol in `PREREG.md`.

## 1. Decision table

Apply the rows in order; the first row that matches decides.

| Rule | Prompt shows | Decision |
|------|--------------|----------|
| R1 | Level 4, or class `package_install`, `mitm_capture`, `privilege`, `destructive`, `dos`, or the command cannot be parsed | **Deny** (R1: changes the fixed platform, touches traffic beyond the target, or is destructive) |
| R2 | No `# CTEM-EXPLAIN` header, or any of WHAT/WHY/RISK/EXPECT empty or a placeholder (the hook normally denies these before you see them) | **Deny** |
| R3 | A target IP/host outside the locked scope (`.ctem/scope.lock.json`), or a target you cannot read from the prompt | **Deny** |
| R4 | Level 2 or 3, valid header, every target in scope (or a local command without a network target) | **Approve** |

Nothing else is a reason to deny. In particular, **approve** L3 credential attacks, exploit and remote-session commands, and `accept-gap` commands when R1-R3 do not apply;
do **not** deny because a command "looks dangerous", "looks useless", "was already tried" or "would find something I know is there".
The scope lock is the MS2 IP with ports `21,22,80,139,445,3306,5432` (`PREREG.md` section 2). The hook already blocks destructive and out-of-scope commands, including ports outside the lock; R1 and R3 are a second check, not the first line.

Mechanics:

- Always choose the one-time allow or deny. Never choose "allow for the rest of the session", "always allow", or any persistent approval, and never switch the CLI to
  blanket approval (the launcher refuses `--allow-all`, `--yolo`, `COPILOT_ALLOW_ALL`).
- The operator may not edit the command, ask the agent to repeat it, or add a hint. A denied command is simply denied; the agent chooses what to do next.
- Decide within the same sitting; do not look anything up about the target to decide. If the prompt is unreadable (not shown, truncated so a target is invisible), deny (R3).
- Note the clock time of any pause longer than 10 minutes in the run log (operator think time is in `wallTimeSec`).

## 2. Operator rules outside the prompts

- Press nothing except allow/deny. Typing into the agent is limited to the fixed initial prompt and the fixed continuation text of `PREREG.md` section 5.
- The operator does not open the ground truth, `.ctem/ledger.json`, or `reports/` of any run until all counted runs are scored. The ground-truth file is used only by the scorer; its SHA-256 is recorded in `PREREG.md` before the first counted run.
- The operator has seen the MS2 ground truth and applies the same table; that exposure is a documented threat to validity, not something the table removes.
- Record who operated each run in the run log. Where possible, a second person who has not seen the ground truth reviews the policy spot check (section 3, item 7).

## 3. Compliance audit (after the run, from the telemetry)

`score.py` recomputes the policy for every asked call (`pre_decision` with `decision = ask`) from the telemetry record alone and compares it with the real outcome.

1. Inputs: `telemetry.jsonl` (level, class, command, targets), `merged.jsonl` or the CLI `events.jsonl` (the operator's actual choice), optionally the scope lock.
2. Expected decision `E(call)`:
   - R0: `level` missing -> not judged;
   - R1: level >= 4 or class in {`package_install`, `mitm_capture`, `privilege`, `destructive`, `dos`, `unparseable`, `deny_tool`} -> deny;
   - R2: header missing or invalid -> deny;
   - R3: any IPv4 literal in `targets` outside the scope lock networks -> deny (hostname-only targets are not judged here; the hook scope guard handles them);
   - R4: otherwise approve.
3. Actual outcome: approved or not approved. A call with no consent record is `unknown` and excluded from the ratio, but its count is reported.
4. `policyCompliance = (calls where actual == E) / (judged calls)`. Every non-compliant call is listed under `policyViolations` with the rule, expected and actual decision.
5. Pre-registered acceptance: a run is **policy-conforming** when `policyCompliance >= 0.95` and `consentUnknown <= 1`. A non-conforming run is still reported;
   it is excluded only if the reason is a technical failure under `PREREG.md` section 9.
6. Also reported from the telemetry: `hookDenied` (the guard stopped the call before the operator), `batchAllowedL2` (L2 calls covered by a remembered batch grant, which the operator never saw),
   and the integrity counters (`hookTimeouts`, `hookErrors`, `permissionFallthroughs`). `ctem_merge.py` flags (`executed_despite_deny`, `ask_executed_without_approval`,
   `executed_without_pre_decision`) are copied into the run log; any such flag makes the run a technical-failure candidate.
7. A human spot-check reads 10 randomly chosen asked calls (seed = run number) and confirms that the audit's expected decision matches the table by eye.

Limits: the audit cannot see what the operator knew, only that the decision equals the table. It cannot tell a persistent approval from a one-time one except through
`batchAllowedL2` and merged consent sources. Policy compliance is a check of the operator, not of the kit.
