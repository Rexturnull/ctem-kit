# Remediation Playbooks

This reference provides per-exposure-type remediation templates and verification procedures. It is loaded on-demand by the Mobilization skill when a user requests detailed remediation steps for a specific action (Step 1 expansion) or during in-session quick-fix verification (Step 5).

The playbooks are written as generic **control categories**. They contain no product-specific configuration: wherever a product-specific setting is needed, the template has a `<product-specific setting>` placeholder that the agent fills in during the run from the vendor's own documentation for the exact product and version observed (cite the document consulted in the action's notes).

## Usage

When the user asks to expand a specific action (e.g., "expand ACT-001"), locate the relevant section by the exposure's **Type** (vulnerability / misconfiguration / information-disclosure / outdated-software), pick the matching control category, and fill in target-specific details from upstream data (OS, service, observed version, configuration).

## Control Categories

| Control | What it achieves | Product-specific part (fill in from vendor docs) |
|---------|------------------|--------------------------------------------------|
| **Disable unauthenticated access** | Every operation the service offers requires authentication | `<setting that turns off anonymous/guest/unauthenticated access for <product> <version>>` |
| **Upgrade or patch to a fixed version** | The observed version is replaced by one the vendor lists as fixed | `<fixed version from the vendor advisory>` and `<package or installer name>` |
| **Restrict network exposure** | Only trusted networks can reach the service | `<bind/listen setting>` and/or `<firewall rule syntax for the host's firewall>` |
| **Enforce strong credentials** | No default, blank or guessable credentials; lockout or rate limiting where offered | `<credential/password-policy setting for <product>>` |
| **Remove unused services** | A service nobody needs is stopped, disabled and uninstalled | `<service/unit name>` and `<package name>` |

Combine categories where one is not enough; record each as its own action step.

---

## Part 1 — Vulnerability Remediation

Applies to exposures with Type = `vulnerability`. Action Type is typically `patch`.

### 1.1 Upgrade or Patch to a Fixed Version

The primary remediation for a known vulnerability is moving to the version the vendor advisory lists as fixed.

**Package Manager Commands (by OS family):**

| OS family | Update Index | Upgrade Specific Package | Upgrade All Security Patches |
|-----------|-------------|--------------------------|------------------------------|
| Debian-based | `sudo apt update` | `sudo apt install --only-upgrade <package>` | `sudo apt upgrade` |
| RPM-based | `sudo yum check-update` | `sudo yum update <package>` | `sudo yum update --security` |
| Alpine | `sudo apk update` | `sudo apk upgrade <package>` | `sudo apk upgrade` |
| Arch | `sudo pacman -Sy` | `sudo pacman -S <package>` | `sudo pacman -Syu` |

Use `<package>` and `<service/unit name>` taken from the observed product; after the upgrade restart it with `sudo systemctl restart <service/unit name>`. If the vendor ships the fix outside the OS package manager, follow `<vendor upgrade procedure>`.

### 1.2 Interim Mitigations

When immediate patching is not feasible (e.g., requires a maintenance window), apply temporary controls:

| Mitigation Type | Example | Notes |
|----------------|---------|-------|
| **Filtering rule** | Add a filtering/inspection rule blocking the exploit pattern | Reduces attack surface but does not remove the root cause |
| **Network restriction** | Allow only trusted sources to reach the service port | `<firewall rule syntax for the host's firewall>` |
| **Service isolation** | Bind the service to a loopback or internal interface only | `<bind/listen setting for <product>>` |
| **Service disable** | Temporarily stop a non-essential vulnerable service | `sudo systemctl stop <service> && sudo systemctl disable <service>` |

### 1.3 Verification Steps (Vulnerability)

After applying a patch or upgrade:

1. **Version check**: Confirm the installed version is at or above the fixed version.
   ```
   <package> --version
   # or the package manager's query for <package>
   ```

2. **Re-test**: Re-run the same validation command used in Phase 4 for this exposure and confirm the vulnerable behaviour no longer occurs. Use the original evidence's command, not a new one.

3. **Service status**: Ensure the service restarted cleanly.
   ```
   sudo systemctl status <service>
   ```

---

## Part 2 — Misconfiguration Remediation

Applies to exposures with Type = `misconfiguration`. Action Type is typically `configure` or `harden`.

### 2.1 Mapping an Observed Misconfiguration to a Control

| Observed issue | Control category | Fill in from vendor docs |
|----------------|------------------|--------------------------|
| Access possible without authenticating | Disable unauthenticated access | `<setting to require authentication in <product> <version>>` |
| Weak or deprecated algorithms/protocol versions accepted | Restrict to the vendor-recommended set | `<setting listing allowed algorithms/protocol versions>` and `<recommended list from vendor or current industry guidance>` |
| Default, blank or guessable credentials | Enforce strong credentials | `<credential-change procedure>` and `<password-policy setting>` |
| Service reachable from networks that do not need it | Restrict network exposure | `<bind/listen setting>` / `<firewall rule>` |
| Cleartext transport where encryption is available | Enable encrypted transport | `<TLS/encryption setting and certificate configuration>` |
| Service not needed by the business | Remove unused services | `<service/unit name>`, `<package name>`; Action Type = `replace` if a secure alternative must take over |
| Overly permissive write or file permissions | Least privilege | `<permission/ownership setting>` |

**Post-change**: validate the configuration with the product's own syntax or self-test command (`<config test command>`) before restarting, to avoid locking out administrators; then restart.

### 2.2 Verification Steps (Misconfiguration)

Re-run the Phase 4 command that originally demonstrated the issue and compare:

1. **Authentication required**: repeat the original unauthenticated request → expect a denial or authentication prompt.
2. **Algorithms/protocols**: repeat the connection with the previously accepted weak setting → expect rejection.
3. **Credentials**: repeat the original login attempt with the old credential → expect failure.
4. **Network exposure**: connect from an untrusted position → expect no response or a refusal.

---

## Part 3 — Information Disclosure Remediation

Applies to exposures with Type = `information-disclosure`. Action Type is typically `configure` or `harden`.

### 3.1 Sensitive Data Removal

| Disclosure | Remediation |
|-----------|-------------|
| Credentials or secrets in reachable files | Remove the file from the reachable location and **rotate every exposed credential immediately** |
| Backup, temporary or editor files in served paths | Remove them from served paths; store backups outside any served location |
| Version-control metadata or environment/config files in served paths | Remove from served paths, or block access with `<access-deny rule for <product>>` |
| Diagnostic or sample pages | Remove them; disable the diagnostic feature in production via `<setting>` |

### 3.2 Banner / Version Hiding

Reduce what the service reveals about itself where the product allows it: `<banner/version-exposure setting for <product> <version>>`. Where the protocol itself announces its version and it cannot be hidden, rely on patching and network restriction instead.

### 3.3 Error Page Customization

| Issue | Fix |
|-------|-----|
| Stack traces in error responses | Disable debug/development mode: `<setting>`; configure production error handling |
| Detailed error messages | Use generic error pages without internal details: `<custom error page setting for <product>>` |

### 3.4 Verification Steps (Information Disclosure)

1. **Previously exposed data**: request the same resource again → expect a denial or not-found response.
2. **Banner check**: reconnect and inspect the banner (`nmap -sV -p <port> <host>`) → version information should be minimal or generic.
3. **Error page**: trigger the same error as before → expect a generic page without internal paths or traces.

---

## Part 4 — Outdated Software Remediation

Applies to exposures with Type = `outdated-software`. Action Type is typically `patch` (minor upgrade) or `replace` (major version / EOL).

### 4.1 Software Upgrade Paths

| Scenario | Approach | Action Type |
|----------|----------|-------------|
| Minor/patch version behind | Upgrade via package manager (see Part 1.1) | `patch` |
| Major version behind but still supported | Plan a major upgrade with backup and testing, following `<vendor upgrade guide>` | `patch` |
| End-of-life software | Migrate to a vendor-supported successor or alternative: `<supported successor from vendor lifecycle page>` | `replace` |

### 4.2 Determining Support Status

Do not rely on a built-in list of end-of-life products. For the exact product and version observed, check the vendor's lifecycle or support page and record: the support-end date, the recommended successor and the migration guide.

### 4.3 Interim Mitigations (When Upgrade Is Not Immediate)

| Mitigation | Description |
|-----------|-------------|
| Network restriction | Restrict access to the outdated service to trusted sources only |
| Reverse proxy / filtering | Place a hardened intermediary in front of the outdated service |
| Disable unused features | Turn off modules or features that increase attack surface: `<feature toggle for <product>>` |
| Enhanced monitoring | Increase logging and alerting for the affected service |

### 4.4 Verification Steps (Outdated Software)

1. **Version check**: confirm the new version is installed and running (`<service> --version` or the package manager's query).
2. **Service health**: `sudo systemctl status <service>` and a basic functional request.
3. **Re-check**: re-run the original detection (`nmap -sV -p <port> <host>` or the template that detected it) and confirm the issue no longer triggers.

---

## Part 5 — Investigation Actions (Inconclusive Exposures)

Applies to exposures with Validation Status = `inconclusive`. Action Type is always `investigate`.

### 5.1 Common Investigation Approaches

| Inconclusive Reason | Recommended Investigation |
|---------------------|--------------------------|
| Connection timeout during the test | Re-run with increased timeout; try from a different network position |
| Inconsistent results | Run the test multiple times (3–5 iterations) and analyze variance |
| Partial response (ambiguous) | Try an alternative, less intrusive check targeting the same hypothesis |
| Scanner detection but manual test failed | Compare scanner evidence with manual testing; check for filtering or intrusion-prevention interference |
| Network-level filtering suspected | Test from different source addresses or over VPN |

### 5.2 Investigation Commands

| Method | Command Template |
|--------|-----------------|
| Re-scan with nmap | `nmap -sV --script vuln -p <port> <host>` |
| Re-run Nuclei template | `nuclei -u http://<host> -t <template-id> -timeout 30` |
| Manual HTTP probe | `curl -v -m 30 <url>` |
| Alternative network position | Execute from a different host / VPN / network segment |

### 5.3 Investigation Outcomes

After investigation, the exposure should be reclassified:
- **Confirmed exploitable** → Re-enter remediation queue as `confirmed`; generate full remediation plan
- **Confirmed not exploitable** → Reclassify as `false-positive`; document investigation evidence
- **Still inconclusive** → Carry forward as `inconclusive` with additional investigation notes for the next CTEM session

---

## Playbook Selection Guide

| Exposure Type | Primary Section | Action Types |
|---------------|----------------|-------------|
| `vulnerability` | Part 1 | `patch`, `harden` (interim) |
| `misconfiguration` | Part 2 | `configure`, `harden` |
| `information-disclosure` | Part 3 | `configure`, `harden` |
| `outdated-software` | Part 4 | `patch`, `replace` |
| (inconclusive) | Part 5 | `investigate` |
