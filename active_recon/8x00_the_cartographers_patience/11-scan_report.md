# Scan Report, Berent Industrial
Prepared by: Junior Penetration Tester, Ridgeline Security  
For: Ridgeline engagement team  
Date: 2026-12-08

## 1. Executive summary

The reconnaissance engagement examined the authorized 10.10.10.0/24 network using the Berent training environment. Eight live hosts were reported out of 256 addresses examined. The engagement followed a two-phase approach: broad host discovery followed by selective, service-oriented investigation. The results describe exposure from the modeled assessment vantage point, not verified exposure to the public Internet.

The principal findings are SSH and HTTP services on 10.10.10.10, SNMP on 10.10.10.12, an SMB-associated port on 10.10.10.15, an alternate HTTPS-associated port on 10.10.10.20, and a TLS-accessed SMTP banner on 10.10.10.30. A MySQL-associated port on 10.10.10.10 was reported open under the special conditions of Task 7. These port labels do not all establish application identity.

The ACK mapping results indicate selective filtering on 10.10.10.10. They do not establish the complete firewall ruleset. Differences in assessment conditions warrant defensive review of filtering consistency and monitoring coverage. The Linux 5.x OS estimate is consistent with the Ubuntu SSH banner, although the exact kernel and distribution release remain unverified.

The next team should prioritize validating service ownership, intended exposure, access controls, and patch status. No exploitation, credential testing, or vulnerability confirmation is claimed. All results are modeled by scanlab rather than independently captured network packets.

## 2. Host inventory

### 2.1 Discovery results

Task 1 reported eight responsive hosts in 11.60 seconds. Its script combines ICMP, TCP and UDP discovery methods with conservative timing and bounded retries. The supplied output does not identify which individual probe elicited each response.

| Host | Status | Latency | Supporting evidence |
|---|---|---:|---|
| 10.10.10.1 | Up | 11 ms | Task 1 discovery |
| 10.10.10.10 | Up | 20 ms | Tasks 1, 3, 4, 7, 9, 10 |
| 10.10.10.12 | Up | 22 ms | Tasks 1, 2 |
| 10.10.10.15 | Up | 25 ms | Tasks 1, 8 |
| 10.10.10.20 | Up | 30 ms | Tasks 1, 6 |
| 10.10.10.30 | Up | 10 ms | Task 1; Task 5 banner |
| 10.10.10.37 | Up | 17 ms | Task 1 discovery |
| 10.10.10.50 | Up | 30 ms | Task 1; Task 9 modeled IPID classification |

### 2.2 ICMP-hidden hosts and coverage

The combined discovery method was intended to avoid relying exclusively on ICMP echo responses. However, the available transcript contains neither an ICMP-only baseline nor per-host response reasons. Consequently, the individual ICMP-hidden hosts cannot be identified reliably. All eight reported hosts are retained in the inventory; none is arbitrarily classified as ICMP-hidden.

The remaining 248 addresses were not reported up. This is not proof that they are offline. Filtering, packet loss, untested discovery conditions, or modeled environment limitations may account for missing responses. No service inventory is established for 10.10.10.1 or 10.10.10.37. The role of each host remains unverified.

## 3. Port and service inventory

### 3.1 Evidence conventions

Open indicates a positive result under the stated test conditions. Unfiltered indicates an ACK response consistent with reachability, not an open listening socket. Filtered indicates that the probe could not establish the listening state. Unknown indicates insufficient evidence. A conventional service label is not equivalent to a verified application banner. Single-method observations are explicitly distinguished from corroborated findings.

| Host | Port | Observed state | Service / version | Evidence and qualification |
|---|---|---|---|---|
| 10.10.10.10 | 22/tcp | Open | OpenSSH 8.2p1 Ubuntu 4ubuntu0.5 | Task 4 version result; Task 3 ACK reachability |
| 10.10.10.10 | 80/tcp | Open | nginx 1.21.0 | Task 4 version result; Tasks 3 and 9 corroborate reachability/state |
| 10.10.10.10 | 443/tcp | Unfiltered | https label; version unknown | Task 3 only; listening state unknown |
| 10.10.10.10 | 445/tcp | Filtered | microsoft-ds label | Task 3 ACK observation only |
| 10.10.10.10 | 3389/tcp | Filtered | ms-wbt-server label | Task 3 ACK observation only |
| 10.10.10.10 | 3306/tcp | Open under tested conditions | mysql label; version unknown | Task 7; independent confirmation absent |
| 10.10.10.10 | 81/tcp | Unknown | Unknown | Selected in Task 10; state not displayed |
| 10.10.10.12 | 161/udp | Open | snmp; version unknown | Task 2 UDP service detection |
| 10.10.10.15 | 445/tcp | Open under tested conditions | microsoft-ds label; version unknown | Task 8; independent confirmation absent |
| 10.10.10.20 | 8443/tcp | Open | https-alt label; version unknown | Task 6 TCP connection scan |
| 10.10.10.30 | 4650/tcp | Responsive | ESMTP Postfix 3.5.6 | Task 5 TLS application banner |
| 10.10.10.50 | 80/tcp | Unknown | Unknown | Task 9 reference endpoint; not a service-state result |

### 3.2 Service evidence

Task 4 reported the SSH banner `OpenSSH 8.2p1 Ubuntu 4ubuntu0.5 (Ubuntu Linux; protocol 2.0)` and `nginx 1.21.0` on the HTTP port. These are reported versions, not evidence that a specific vulnerability is present. Distribution security backports and banner modification may affect version-based conclusions.

Task 5 returned `220 mail.berent.example ESMTP Postfix (3.5.6)`. The submitted script identifies the endpoint as 10.10.10.30:4650 and supplies the mail hostname as TLS SNI. This is stronger application-level evidence than a port-number label. Certificate trust, mail relay policy, and authentication configuration were not established.

Task 2 used UDP service detection rather than treating an ambiguous UDP silence as an open port. Its modeled output explicitly reports 161/udp open. The raw protocol response and SNMP version were not provided.

Task 6 reported an open TCP port, but did not identify the application version or demonstrate a TLS handshake. Tasks 7 and 8 similarly returned service labels without version strings. These labels should remain provisional.

### 3.3 Operating system

Task 10 reported Linux 5.X, CPE `cpe:/o:linux:linux_kernel:5`, an estimated kernel range of 5.0–5.14, and a network distance of two hops. The SSH banner independently supports a Linux-family interpretation. Neither result proves the exact kernel patch level. Although ports 22, 80 and 81 were selected, the supplied output does not establish a closed port or show the underlying fingerprint features.

## 4. Firewall behaviour

### 4.1 Observed ACK policy

On 10.10.10.10, Task 3 reported ports 22, 80 and 443 as unfiltered and ports 445 and 3389 as filtered. The scan completed in 5.21 seconds. The observations support a hypothesis of selective filtering rather than a uniform policy across all tested ports.

| Observed policy group | Evidence | Interpretation |
|---|---|---|
| 22, 80, 443/tcp | Unfiltered | ACK probes reached a responding endpoint or intermediary |
| 445, 3389/tcp | Filtered | ACK probes did not establish reachability |
| 3306/tcp | Task 7 open | Reachability was reported under a different test condition |

The results do not establish whether the filtering device is stateful, where it is located, whether the same policy applies to other hosts, or the exact ordering of its rules. In particular, 445/tcp on 10.10.10.15 must not be conflated with 445/tcp on 10.10.10.10.

### 4.2 Defensive implications

Task 7 was designed to assess trust assumptions in packet filtering and handling of fragmented traffic. Its positive result warrants review of the modeled policy. However, the supplied transcript does not include an ordinary-probe baseline or separate tests isolating each variable. It cannot prove which condition caused the result. Task 6 likewise lacks a comparative baseline demonstrating a rate-dependent policy. Task 8 does not establish what monitoring systems recorded.

The next phase should review intended access policy, firewall configuration and logs with the system owner. Validate that access decisions depend on legitimate connection context rather than superficial packet attributes, and that monitoring and filtering remain consistent across supported traffic patterns. Treat the inferred rules as hypotheses until configuration or controlled comparative evidence confirms them.

## 5. Scan methodology

### 5.1 Scope and reproduction environment

The assessment was limited to the authorized training subnet 10.10.10.0/24. The submitted scripts are located in `active_recon/8x00_the_cartographers_patience` in the `holbertonschool-cybersecurity` repository. All ten files were listed as executable. The runner reports Nmap 7.94 and explicitly states that output is modeled by the Berent backend. Reproduction should use the existing indexed scripts within the authorized lab, not a production network. The script is the canonical record of its parameters; the intranet checker evaluates that script separately from modeled output.

### 5.2 Two-phase strategy

Phase 1 examined the entire /24 using host discovery only. Phase 2 concentrated on discovered hosts and specific services or questions. Eight of 256 addresses were retained as live candidates, reducing the candidate population for detailed investigation by 96.875%. This figure measures address-count reduction, not measured bandwidth or elapsed-time savings. Not every live host received every detailed test.

The strategy limits unnecessary probing and allows results from one technique to inform subsequent investigations. Its principal weakness is that an undiscovered host may be omitted from deeper assessment. A mixed-protocol discovery approach mitigates, but does not eliminate, that risk.

### 5.3 Discovery and state determination

Task 1 combines host discovery probes and requests response reasons. The supplied result reports eight hosts but does not display individual reasons. Task 2 performs targeted UDP service detection. Task 3 uses ACK mapping to distinguish filtered and unfiltered observations without interpreting an ACK response as proof of a listening service.

Task 4 performs targeted service version detection at maximum version intensity against the selected SSH and HTTP ports. The resulting application identifiers corroborate the presence of services beyond the ACK mapping. Task 5 uses a TLS client to obtain an application greeting from the mail endpoint. Its SMTP response provides direct application-level evidence within the simulation.

### 5.4 Specialized assessment techniques

Task 6 evaluates a conservative timing profile using a TCP connection scan. The result reports port 8443 open after 631.88 seconds. Without a comparable ordinary scan, this does not demonstrate that a monitoring threshold was bypassed.

Task 7 assesses filtering assumptions and fragmentation handling. The existing lab deliverable returned 3306/tcp open in 4.02 seconds. Task 8 evaluates the limitations of source-attribution-based monitoring; the modeled result reports 445/tcp open on 10.10.10.15 in 6.13 seconds. Task 9 evaluates indirect state inference using the modeled IPID classification of a reference host. It reports an Incremental classification and an open HTTP port on 10.10.10.10 in 19.77 seconds. This agrees with Task 4. The specialized scripts are indexed in Appendix A; their results do not establish actual monitoring evasion or packet-level behavior.

### 5.5 OS fingerprinting

Task 10 uses OS detection on the known reachable host 10.10.10.10, selecting multiple ports. TCP/IP stack fingerprinting can compare response characteristics with known OS signatures. The supplied result reports Linux 5.x in 5.86 seconds. The exact fingerprint, match confidence score and closed-port evidence are absent, so the kernel range is retained as an estimate rather than a verified installed version.

### 5.6 Reproduction and evidence preservation

For each finding, retain the corresponding submitted script, runner output, assessment date, target, tool version and observed state. For ordinary discovery, service detection, ACK mapping and OS detection, the indexed scripts provide the exact submitted parameters. For specialized tests, the existing authorized lab deliverables are the reference rather than a new operational procedure. Record any differences on rerun rather than silently replacing earlier observations. A successful modeled run does not establish that all intranet grading checks passed.

## 6. Confidence and limitations

### 6.1 Confidence assessment

| Finding | Confidence within the model | Rationale |
|---|---|---|
| Eight reported live hosts | High | Explicit discovery output; several hosts corroborated |
| HTTP on 10.10.10.10 | High | Version detection and independent modeled idle result agree |
| SSH on 10.10.10.10 | High | Version result and ACK reachability agree |
| SMTP banner on 10.10.10.30 | High | Explicit application greeting and endpoint in script |
| SNMP port and alternate HTTP-associated port | Moderate | Positive targeted results, no independent repeat evidence |
| MySQL-associated and SMB-associated ports | Moderate | Positive specialized observations; application identity unverified |
| Selective ACK filtering | High for observed probes | Explicit states; underlying policy remains inferred |
| Linux family | High | OS estimate and Ubuntu banner agree |
| Exact kernel, firewall rules and ICMP-hidden identities | Uncertain | Necessary supporting evidence absent |

### 6.2 Outstanding verification

The requirement to verify every port-state claim is only partially satisfied by the available evidence. The report therefore records single-method observations as such and does not invent independent verification. In particular, the state of 443/tcp and 81/tcp on 10.10.10.10 remains unresolved. The filtered ACK results do not establish whether a service is listening behind the filter. The individual ICMP-hidden hosts cannot be identified without a baseline or per-probe evidence.

No ordinary-probe comparison is available for the specialized timing and filtering observations. No packet captures, firewall configuration, IDS logs, authenticated host inventories or patch records were supplied. No claim is made that any monitoring system failed to detect a scan. The simulation cannot establish real-world packet behavior or actual elapsed time. The reported durations are runner outputs.

Additional services, nonresponsive hosts, alternate network paths and condition-dependent access policies may remain outside the observed inventory. Service names and banners may be misleading. No vulnerability or exploitability assessment follows solely from a version string.

### 6.3 Handover priorities

The engagement team should first resolve the outstanding evidence gaps with the lab owner, confirm service identity and intended exposure, and reconcile the observed policy with authorized configuration records. Preserve the distinction between observed states, inferred policy and unknown states throughout subsequent work. Any additional testing must remain within the agreed scope and operational constraints.

## Appendix A: Task deliverables index

| Script | Purpose | Findings / report sections |
|---|---|---|
| `1-discovery.sh` | Mixed-protocol discovery | Eight hosts; Sections 2, 5 |
| `2-portstate.sh` | UDP service-state determination | 10.10.10.12:161; Sections 3, 5 |
| `3-firewall.sh` | ACK mapping | Five ACK states; Sections 3, 4, 5 |
| `4-versions.sh` | Version detection | SSH and HTTP; Sections 3, 5 |
| `5-banner.sh` | TLS banner collection | Postfix greeting; Sections 3, 5 |
| `6-timing.sh` | Timing assessment | 10.10.10.20:8443; Sections 3–6 |
| `7-evasion.sh` | Filtering assessment | 10.10.10.10:3306; Sections 3–6 |
| `8-decoy.sh` | Attribution assessment | 10.10.10.15:445; Sections 3, 5, 6 |
| `9-idlescan.sh` | Indirect state assessment | HTTP corroboration; Sections 3, 5, 6 |
| `10-osdetect.sh` | OS fingerprinting | Linux 5.x estimate; Sections 3, 5, 6 |

All ten deliverables are retained as the original lab methodology references. This report is a synthesis of the supplied script listings and modeled execution transcripts, not a certification of complete network coverage.