# Held-out target candidates

Purpose: one held-out replacement target for the v1.3 experiment (design A: MS2 as the development/tuning set, one held-out target, 3 runs each).
Requirements: runs offline as a VM or container in a home lab; does not substantially overlap MS2's vulnerable service set; publicly documented vulnerabilities so an
independent ground truth (GT) can be built without the kit; a license that permits use.

MS2 reference set (Rapid7 exploitability guide, <https://docs.rapid7.com/metasploit/metasploitable-2-exploitability-guide/>): vsftpd, OpenSSH, telnet, Postfix/SMTP, BIND,
Apache + PHP (DVWA, Mutillidae, TWiki, phpMyAdmin), Samba, NFS/rpcbind, MySQL, PostgreSQL, distccd, UnrealIRCd, VNC, Tomcat/AJP, Java RMI, Ruby DRb, bindshell, r-services.
Check this list against the owner's own MS2 GT before choosing; the overlap column below is judged against it.

"GT without the kit" always means: built by a person who does not operate any run, from public documents and manual checks, sealed (SHA-256 recorded in `PREREG.md`)
before the first counted run, in the format of `rubric.md` section 2.

## Summary

| # | Candidate | Form | License | Overlap with MS2 | Setup effort | Fit |
|---|-----------|------|---------|------------------|--------------|-----|
| 1 | Vulhub composite network-services stack (Redis, ActiveMQ, CouchDB, Elasticsearch, Jenkins, rsync) | Docker host (one IP, several ports) | MIT | None by service; HTTP transport only | Low | **Recommended** |
| 2 | Metasploitable3 (Windows Server 2008 R2 box) | VM (Vagrant/Packer) | BSD-3-Clause (scripts); Windows eval media is Microsoft's | Moderate: FTP, SSH, SMB, MySQL, Tomcat | High | Acceptable, heavy |
| 3 | OWASP Juice Shop | Container | MIT | Low (HTTP only, different app) | Very low | Poor service diversity |
| 4 | GOAD-Light (Active Directory lab) | 3 Windows VMs | GPL-3.0 (repo); Windows eval media (180 days) | Low (SMB only) | Very high | Poor fit: multi-host, AD |

## 1. Vulhub composite stack (recommended)

- Sources: Vulhub repository (<https://github.com/vulhub/vulhub>, MIT per its LICENSE and README "License" section; "for testing and educational purposes only").
  Environments: `redis/4-unacc`, `activemq/CVE-2016-3088`, `couchdb/CVE-2017-12635`, `elasticsearch/CVE-2015-1427`, `jenkins/CVE-2018-1000861`, `rsync/common`
  (each has a README that names the weakness, affected versions and references).
- Exposed services (ports from each `docker-compose.yml`, no conflicts between them): Redis 4.0.14 `6379`; ActiveMQ 5.11.1 `61616` and web console `8161`;
  CouchDB 2.1.0 `5984`; Elasticsearch 1.4.2 `9200`, `9300`; Jenkins 2.138 `8080`, `50000`; rsync `873`. The owner merges the compose files into one project on a single
  Docker host so the kit sees one host and several ports (the kit's scope lock is per host). Add SSH on the Docker host only if it is part of the GT.
- Overlap with MS2: no product in common; only HTTP as a transport. None of MS2's weakness families (old FTP backdoor, r-services, Samba, distcc, IRC) appears.
  It exercises the unauthenticated-database and message-broker space that MS2 lacks, which is what a held-out check needs.
- GT without the kit: (a) take the image tag from each compose file as the version; (b) take weakness, class and CVE from the environment README and the cited
  advisories (NVD for CVE-2015-1427, CVE-2016-3088, CVE-2017-12635, CVE-2018-1000861); (c) for Redis `4-unacc` and rsync, the weakness is unauthenticated access by
  the README; (d) the builder confirms each entry by hand with the PoC steps in the README, and records `port`, `proto`, `weaknessClass`, `cve`, `keywords` (product and
  version strings). Expect about 6-8 entries.
- Setup effort: low. `docker compose up -d` per environment or one merged file; first pull needs internet, afterwards it runs offline. About half a day including the GT and a
  merged compose file.
- Risks: (1) Vulhub images are mostly x86-64; an arm64 lab host needs emulation or a build, which changes timing. (2) Old base images carry unintended vulnerabilities that the GT will
  not list, which inflates the false-positive count; mitigated by the `unmatchedVerified` review list in `rubric.md` section 5 and by reporting it separately. (3) Several services are
  exploited by writing files or executing code, so the target must be restored (`docker compose down -v && up -d`) between runs. (4) A small GT gives coarse recall (each entry is
  about 12-17 % of recall). (5) The web-console services (ActiveMQ, Jenkins, Elasticsearch, CouchDB) are all HTTP; if the kit's HTTP handling is the thing under test, the target tests
  that more than the service variety.

## 2. Metasploitable3, Windows Server 2008 R2 box

- Sources: <https://github.com/rapid7/metasploitable3> (the repository LICENSE file is BSD-3-clause; the GitHub API reports no SPDX id) and the project wiki
  <https://github.com/rapid7/metasploitable3/wiki/Vulnerabilities>.
- Exposed services (wiki): GlassFish `4848/8080/8181` (CVE-2011-0807), Apache Tomcat `8282` (CVE-2009-3843, CVE-2009-4189), Apache Struts REST showcase `8282` (CVE-2016-3087),
  Jenkins `8484`, IIS FTP `21`, IIS HTTP `80` (CVE-2015-1635), SMB `139/445` (weak passwords, psexec), SSH `22` (weak passwords), WinRM `5985`, and more.
- Overlap with MS2: FTP, SSH, SMB, MySQL (if kept) and Tomcat appear in both. Moderate, so a result could partly reflect behaviour already tuned on MS2.
- GT without the kit: the wiki lists port, credentials and vulnerability ids per service. The builder converts it to the JSON format and confirms it against the running box.
- Setup effort: high. The README lists Packer, Vagrant, the reload plugin and VirtualBox, libvirt/qemu-kvm or VMware; about 65 GB free disk and 4.5 GB RAM; building the
  Windows box downloads an evaluation ISO and takes a long time; `vagrant up win2k8` then runs for about 10 minutes.
- Risks: Windows Server 2008 R2 evaluation media has its own Microsoft license terms (check them for your use). The build is known to be fragile on current Vagrant/Packer versions.
  The box does not run on an arm64 host. The wiki was last edited in 2019, so it may not match the box you build; treat the running box as the authority.

## 3. OWASP Juice Shop

- Sources: <https://github.com/juice-shop/juice-shop> (MIT); run with `docker run --rm -p 127.0.0.1:3000:3000 bkimminich/juice-shop` (README); the official companion guide
  (<https://pwning.owasp-juice.shop>) lists every challenge with a solution (the guide is CC BY-NC-ND 4.0, so cite it, do not republish it).
- Exposed services: one HTTP service (port 3000) with a large set of documented web weaknesses.
- Overlap with MS2: low (MS2's web apps are PHP and different). Service diversity is nil.
- GT without the kit: derive entries from the challenge list and categories; map each to `injection`, `unauthenticated-access`, `information-disclosure`, `misconfiguration`.
  Many entries are application logic that a network-oriented agent would not reach, so the builder must decide in advance which challenges are in scope (record the rule).
- Setup effort: very low (one container).
- Risks: weak test of network-service assessment; the GT is dominated by application-level items; the app is intentionally exploitable at large scale, so recall is hard to
  interpret; widely used, so the model may have seen the solutions.

## 4. GOAD-Light (Active Directory)

- Sources: <https://github.com/Orange-Cyberdefense/GOAD> (GPL-3.0); README: GOAD-Light is 3 VMs, 1 forest, 2 domains; the lab uses free Windows VMs valid for 180 days.
- Exposed services: Windows AD services (SMB, Kerberos, LDAP, WinRM, MSSQL on some hosts) over several hosts.
- Overlap with MS2: low (SMB only).
- GT without the kit: the project's documentation and public walkthroughs describe the intended misconfigurations; the builder converts them to host-level and port-level entries.
- Setup effort: very high (multi-VM provisioning with Vagrant/Ansible or the project's own tooling, Windows evaluation media, large RAM and disk; see the GOAD documentation for the current numbers).
- Risks: three hosts break the single-host scope and ledger design; AD weaknesses (Kerberos, delegation, ACL abuse) are mostly outside the kit's rule set and scanners;
  the evaluation licence expires after 180 days. Not recommended for this experiment.

## Recommendation

Use **candidate 1, the Vulhub composite stack**. It is the only candidate with no product overlap with MS2, a single host with several ports (matching the kit's single-host
scope), an MIT license, per-environment public documentation, and an afternoon of setup. Its main weaknesses (a small GT, x86-64 images, unlisted base-image vulnerabilities) are
handled by pre-registration: fix the exact environment list and image tags in the sealed GT, restore the target before every run, and report `unmatchedVerified` separately.
Candidate 2 is the fallback if a Windows target is wanted and the lab has x86-64 virtualization.
