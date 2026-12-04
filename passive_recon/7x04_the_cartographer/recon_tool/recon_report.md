# Reconnaissance Report — The Cartographer

**Vanguard Security**

| Document information | Details |
| --- | --- |
| Engagement | Cartograph Attack Surface Reconnaissance |
| Project | M7 Capstone — 7x04 The Cartographer |
| Prepared by | Reconnaissance Specialist |
| Prepared for | Marcus Bauer — Lead Red Teamer |
| Authorized target | cartograph.example |
| Assessment date | 2026-12-04 |
| Classification | Confidential — Internal Engagement Use |
| Version | 1.0 |
| Assessment type | Unauthenticated pre-engagement reconnaissance |
| Result status | Completed pipeline with partial findings |

---

## 1. Executive Summary

Vanguard Security conducted an authorized reconnaissance assessment of the Cartograph test environment using The Cartographer, a modular Python reconnaissance tool.

The objective was to identify the target's attack surface, correlate findings from multiple reconnaissance layers, enforce engagement scope and provide a prioritized inventory for the subsequent vulnerability analysis phase.

The full reconnaissance pipeline started on 2026-12-04 at 12:24:31 and completed at 13:06:17 according to the execution log. The generated report timestamp is 13:06:17 UTC. The recorded execution duration was approximately 41 minutes and 46 seconds.

All five reconnaissance modules completed:

- DNS enumeration.
- Subdomain discovery.
- Port and service scanning.
- HTTP fingerprinting.
- TLS certificate inspection.

The assessment produced:

| Metric | Result |
| --- | --- |
| Modules executed | 5 |
| Failed modules | 0 |
| Correlated in-scope asset records | 13 |
| Hostnames with observed open ports | 8 |
| Distinct scanned IPv4 addresses | 7 |
| Hostname-associated service records | 34 |
| Distinct open IP/port combinations | 29 |
| Validated subdomain candidates | 7 |
| Wildcard candidates filtered | 49 |
| TLS certificate observations | 3 |
| Unique observed leaf certificates | 1 |
| Blocked out-of-scope references | 3 |
| HTTP certificate verification errors | 3 |
| Partial results | Yes |

The highest-priority finding is the management interface at `admin.cartograph.example:54321`, which exposes an HTTP service identified as nginx 1.18.0. HTTP response content identifies it as the Cartograph Management Console.

A second important finding is `internal-svc.cartograph.example`, whose HTTP response describes an internal tooling endpoint.

The customer portal declares Django 3.2.18 through HTTP headers and HTML metadata. TLS inspection also revealed the previously unconfirmed hostname `internal-mgmt.cartograph.example` through certificate SAN entries.

The oldest technology release identified by the tool's available release-date database is nginx 1.18.0, released on 2020-04-21. This does not independently establish its installed patch level or vulnerability status.

No exploitation or authentication testing was performed. No vulnerability was confirmed through this reconnaissance assessment alone.

The recommended next phase is an authorized vulnerability analysis focusing on management-service exposure, internal service ownership, application version validation and TLS trust configuration.

## 2. Scope and Rules of Engagement

### 2.1 Authorized scope

The authorized domain was:

```text
cartograph.example
```

The assessment was limited to valid in-scope hostnames, individually resolved and registered lab IP addresses and authorized network services.

The reconnaissance activities included:

- DNS record enumeration.
- Bounded subdomain discovery.
- TCP connect scanning and service identification.
- HTTP response and metadata inspection.
- TLS handshakes and certificate inspection.
- Cross-module evidence correlation.

Credential attacks, authentication bypass, exploitation, destructive requests, target login and denial-of-service testing were excluded.

### 2.2 Scope enforcement results

The scope guard recorded the following blocked references:

| Reference | Discovery context | Decision |
| --- | --- | --- |
| `::1` | DNS AAAA record and portscan network validation | Blocked from port scanning |
| `cdn.partner-cdn.test` | External HTML asset reference | Blocked |
| `assets.partner-cdn.test` | External certificate SAN | Blocked |

The IPv6 loopback address was retained as DNS evidence but excluded from the authorized IPv4 scan policy.

External domain references were retained for traceability rather than actively investigated.

These records demonstrate that the application-level scope checks rejected the observed scope traps. They do not constitute independent network-level proof of every action performed internally by third-party components.

## 3. Attack Surface Inventory

### 3.1 DNS and infrastructure layer

The DNS module identified the following records.

| Record | Name or value |
| --- | --- |
| A | 127.40.0.10 |
| AAAA | ::1 |
| NS | ns1.cartograph.example |
| MX | Priority 10, mail.cartograph.example |
| SPF | v=spf1 include:_spf.cartograph.example -all |
| DMARC | v=DMARC1; p=none; rua=mailto:dmarc@cartograph.example |
| CAA | 0 issue letsencrypt.org |
| SOA primary nameserver | ns1.cartograph.example |
| SOA responsible mailbox | hostmaster.cartograph.example |
| SOA serial | 2026040101 |
| SOA refresh | 3600 |
| SOA retry | 1800 |
| SOA expire | 1209600 |
| SOA minimum | 3600 |

Two SRV records were observed:

| Record owner | Priority | Weight | Port | Target |
| --- | --- | --- | --- | --- |
| _autodiscover._tcp.cartograph.example | 10 | 5 | 443 | portal.cartograph.example |
| _sip._tcp.cartograph.example | 10 | 5 | 5060 | sip.cartograph.example |

The SPF policy references an additional DNS name. The DMARC policy uses `p=none`, indicating monitoring rather than a requested quarantine or rejection policy. These are observed DNS declarations, not proof of effective mail-security enforcement.

The SIP service declaration does not establish that TCP port 5060 is reachable. No open SIP service was confirmed during this run.

### 3.2 Subdomain discovery layer

The subdomain module validated 56 unique candidates.

Three randomly generated wildcard control names returned the following address:

```text
127.40.0.70
```

The module filtered 49 candidates matching the wildcard behavior and retained seven validated subdomain candidates.

| Validated hostname | IPv4 address |
| --- | --- |
| admin.cartograph.example | 127.40.0.40 |
| api.cartograph.example | 127.40.0.30 |
| internal-svc.cartograph.example | 127.40.0.50 |
| mail.cartograph.example | 127.40.0.60 |
| ns1.cartograph.example | 127.40.0.53 |
| portal.cartograph.example | 127.40.0.20 |
| www.cartograph.example | 127.40.0.10 |

No approved live Subfinder providers were configured during this run.

The module used the supplied offline Subfinder fixture, which contained the www, portal, api and mail hostnames. These candidates were subsequently validated through DNS.

The fixture is not evidence of live passive-provider discovery.

The wildcard filter reduced false positives but may also exclude legitimate hosts sharing the wildcard address.

### 3.3 Network and service layer

The portscan module identified open TCP ports on seven distinct IPv4 addresses.

| Hostname | IP address | Open TCP ports |
| --- | --- | --- |
| cartograph.example | 127.40.0.10 | 22, 80, 443, 3000, 3001 |
| www.cartograph.example | 127.40.0.10 | 22, 80, 443, 3000, 3001 |
| portal.cartograph.example | 127.40.0.20 | 22, 80, 443, 3000, 3001 |
| api.cartograph.example | 127.40.0.30 | 22, 80, 3000, 3001 |
| admin.cartograph.example | 127.40.0.40 | 22, 3000, 3001, 54321 |
| internal-svc.cartograph.example | 127.40.0.50 | 22, 80, 3000, 3001 |
| ns1.cartograph.example | 127.40.0.53 | 22, 3000, 3001 |
| mail.cartograph.example | 127.40.0.60 | 22, 80, 3000, 3001 |

The root domain and www hostname share the same IPv4 address. They remain separate hostname records because a shared IP address does not prove that virtual hosts represent the same application.

The inventory contains 34 hostname-associated service records but only 29 distinct open IPv4 address and TCP port combinations.

### 3.4 Service identification

| Port | Service identification | Product and version | Confidence |
| --- | --- | --- | --- |
| 22/tcp | SSH | OpenSSH 8.9p1 Ubuntu 3ubuntu0.15 | Confirmed |
| 80/tcp | HTTP | nginx 1.18.0 | Confirmed |
| 443/tcp | HTTP over TLS | nginx 1.18.0 | Confirmed |
| 3000/tcp | ppp | Unknown | Unknown |
| 3001/tcp | nessus | Unknown | Unknown |
| 54321/tcp | HTTP | nginx 1.18.0 | Confirmed |

The OpenSSH and nginx identifications were produced by Nmap's service probes with a recorded confidence value of 10.

The service labels `ppp` and `nessus` were derived from Nmap's port table, with a confidence value of 3 and no identified product or version.

The open-port observations are meaningful, but the actual applications behind ports 3000 and 3001 remain unidentified. These labels must not be interpreted as confirmation that PPP or Nessus is installed.

Service version fingerprints do not independently establish installed package versions, vendor backports or vulnerability status.

### 3.5 HTTP and application layer

The HTTP fingerprint module recorded the following technologies:

| Asset | Technology | Version | Confidence |
| --- | --- | --- | --- |
| cartograph.example | nginx | 1.18.0 | Declared |
| www.cartograph.example | nginx | 1.18.0 | Declared |
| portal.cartograph.example | nginx | 1.18.0 | Declared |
| portal.cartograph.example | Django | 3.2.18 | Declared |
| portal.cartograph.example | Python | Unknown | Suspected |
| api.cartograph.example | nginx | 1.18.0 | Declared |
| admin.cartograph.example | nginx | 1.18.0 | Declared |
| internal-svc.cartograph.example | nginx | 1.18.0 | Declared |
| mail.cartograph.example | nginx | 1.18.0 | Declared |

#### Customer portal

The Django framework fingerprint was supported by:

```text
X-Powered-By: Django/3.2.18
Meta generator: Django/3.2.18
Cookie: csrftoken=
```

The HTTP header and HTML generator agree on the declared framework version. The CSRF cookie provides an additional framework-related clue.

However, these observations are not independent proof of the installed Django version. The correlated record retains differences between the versioned declaration and the unversioned cookie-based inference.

Python is inferred from the Django framework, but its runtime version was not identified.

#### Management interface

The management service was observed at:

```text
admin.cartograph.example:54321
```

The response content included:

```text
Cartograph Management Console
Restricted operations interface.
Node management and deployment controls.
```

This supports the interpretation that the endpoint has an administrative purpose.

The assessment did not establish whether the underlying management functions are accessible without authentication.

#### Internal service

The endpoint `internal-svc.cartograph.example:80` returned content identifying itself as:

```text
internal-svc
Internal tooling endpoint.
```

This supports its classification as an internal-service candidate. Its actual business function, intended audience and access restrictions remain unverified.

#### Public metadata

The root and www hostnames returned the following robots.txt content:

```text
User-agent: *
Disallow: /tmp/
Sitemap: https://cartograph.example/sitemap.xml
```

Their security.txt responses contained:

```text
Contact: mailto:security@cartograph.example
Policy: https://cartograph.example/security
```

The `/tmp/` entry is a disclosed path, not evidence that the path is accessible or contains sensitive information.

The admin, internal-svc and mail hosts also returned content for the requested metadata paths. However, these responses contained generic application content rather than recognizable robots.txt or security.txt records.

They are therefore retained as HTTP response evidence, not treated as valid metadata files.

#### External dependency reference

The HTTP module encountered the following external asset reference:

```text
cdn.partner-cdn.test
```

The scope guard blocked it. The external resource was not fetched by the HTTP module.

### 3.6 TLS and certificate layer

TLS inspection recorded certificates on the following endpoints:

| Endpoint | Negotiated protocol | Cipher | Self-signed indicator |
| --- | --- | --- | --- |
| cartograph.example:443 | TLSv1.3 | TLS_AES_256_GCM_SHA384 | False |
| www.cartograph.example:443 | TLSv1.3 | TLS_AES_256_GCM_SHA384 | False |
| portal.cartograph.example:443 | TLSv1.3 | TLS_AES_256_GCM_SHA384 | False |

All three observations contained the same leaf certificate fingerprint.

| Certificate attribute | Observed value |
| --- | --- |
| Subject | CN=cartograph.example,O=Cartograph,C=ES |
| Issuer | CN=Cartograph Lab CA,O=Cartograph Lab CA,C=ES |
| Valid from | 2024-01-01 00:00:00 UTC |
| Expiry | 2027-01-01 00:00:00 UTC |
| Serial number | 4001 |
| Signature algorithm OID | 1.2.840.113549.1.1.11 |
| Signature hash | SHA-256 |
| Cipher strength | 256 bits |
| Observed supported protocols | TLS 1.2 and TLS 1.3 |
| Trust verified | False |
| Confidence | High |

SHA-256 certificate fingerprint:

```text
4ac7e11200d99a817cfa5fcd6fa347a729b11329f34eebb4325d9304e46ad402
```

The certificate was within its recorded validity period at the assessment date and was approaching expiry on 2027-01-01.

The following Subject Alternative Names were observed:

- cartograph.example
- www.cartograph.example
- portal.cartograph.example
- api.cartograph.example
- internal-mgmt.cartograph.example
- assets.partner-cdn.test

The hostname `internal-mgmt.cartograph.example` is particularly relevant because it suggests an internal management function not confirmed by the earlier network inventory.

Its existence as a certificate SAN is confirmed. Its existence as a reachable management service remains suspected.

The external SAN `assets.partner-cdn.test` was recorded and blocked from active investigation.

No self-signed certificate was observed among the three inspected endpoints according to the tool's subject-equals-issuer heuristic. This does not establish that no self-signed service exists elsewhere in the authorized environment.

Certificate collection was performed without trust verification. The results describe observed certificates, not verified trust chains.

### 3.7 Correlated asset inventory

The correlation engine produced 13 in-scope records.

| Asset | Confidence | Priority | Classification |
| --- | --- | --- | --- |
| admin.cartograph.example | Confirmed | 73 | Observed network services |
| internal-svc.cartograph.example | Confirmed | 48 | Observed network services |
| portal.cartograph.example | Confirmed | 35 | Observed network services |
| internal-mgmt.cartograph.example | Suspected | 30 | Certificate-only reference |
| cartograph.example | Confirmed | 25 | Observed network services |
| www.cartograph.example | Confirmed | 25 | Observed network services |
| api.cartograph.example | Confirmed | 18 | Observed network services |
| mail.cartograph.example | Confirmed | 18 | Observed network services |
| ns1.cartograph.example | Confirmed | 11 | Observed network services |
| _autodiscover._tcp.cartograph.example | Unknown | 0 | DNS record owner |
| _dmarc.cartograph.example | Unknown | 0 | DNS record owner |
| _sip._tcp.cartograph.example | Unknown | 0 | DNS record owner |
| sip.cartograph.example | Unknown | 0 | DNS service target |

The total of 13 represents correlated records, not 13 confirmed running hosts.

Eight hostnames have observed open ports, while five records represent DNS metadata, a DNS service target or a certificate-only reference.

## 4. Prioritized Targets for Vulnerability Analysis

The following priorities were generated by the attack surface output module.

The scores are reconnaissance heuristics. They are not CVSS scores or confirmed vulnerability severity ratings.

### Priority 1 — Management interface

**Asset:** admin.cartograph.example:54321

**Priority score:** 73

**Evidence:**

- DNS-validated hostname.
- Open non-standard TCP port 54321.
- Nmap identification of nginx 1.18.0.
- HTTP server header declaring nginx 1.18.0.
- HTTP content identifying a management console.

**Justification:**

The endpoint combines an administrative hostname, an unusual web-service port and application content describing management operations.

Its intended administrative role makes it the strongest candidate for subsequent security review.

**Recommended next phase:**

Confirm service ownership, intended exposure, authentication requirements, access-control policy and actual software maintenance status.

### Priority 2 — Internal tooling service

**Asset:** internal-svc.cartograph.example:80

**Priority score:** 48

**Evidence:**

- DNS-validated hostname.
- Open TCP port 80.
- nginx 1.18.0 identified by Nmap and declared in HTTP headers.
- Response content describing an internal tooling endpoint.

**Justification:**

The service appears to have an internal operational purpose while remaining reachable from the reconnaissance workstation.

This warrants a review of its intended network exposure and security controls.

**Recommended next phase:**

Confirm the service's purpose, ownership, authorized access paths and segmentation requirements.

### Priority 3 — Customer portal

**Asset:** portal.cartograph.example

**Observed web ports:** 80 and 443

**Priority score:** 35

**Evidence:**

- nginx 1.18.0 service fingerprint.
- Django 3.2.18 declared through headers and HTML metadata.
- Framework-related CSRF cookie.
- Observed TLS certificate.
- HTTPS certificate verification failure in the HTTP module.

**Justification:**

The portal provides a framework-based application surface with multiple independently collected evidence types.

The declared framework version and certificate trust configuration require further validation.

**Recommended next phase:**

Review the actual framework and server versions, vendor security maintenance status, application security controls and approved TLS trust configuration.

### Priority 4 — Certificate-disclosed management hostname

**Asset:** internal-mgmt.cartograph.example

**Priority score:** 30

**Confidence:** Suspected

**Evidence:**

The hostname appears in the SAN list of the certificate observed on the root, www and portal HTTPS endpoints.

**Justification:**

The name suggests a management-related asset that was not established as an active network endpoint.

Its priority reflects the potential relevance of the name, not confirmed service exposure.

**Recommended next phase:**

Confirm the hostname's ownership, DNS status, intended function and authorization before treating it as an active vulnerability-analysis target.

### Priority 5 — Corporate website

**Asset:** cartograph.example

**Observed web ports:** 80 and 443

**Priority score:** 25

**Evidence:**

- nginx 1.18.0 service and HTTP fingerprints.
- Open SSH and additional unidentified TCP services.
- Public robots.txt and security.txt content.
- Observed TLS certificate.
- HTTPS certificate verification failure in the HTTP module.

**Justification:**

The corporate website provides multiple observable service and application layers.

Its shared IPv4 address with www also requires careful virtual-host attribution.

**Recommended next phase:**

Validate software versions, review public metadata, confirm service necessity and assess the certificate trust configuration.

The www hostname received the same priority score of 25. The generated ordering placed the root domain first. This tie does not imply a meaningful difference in vulnerability severity.

## 5. Methodology

### 5.1 DNS enumeration

**Module:** `modules/dns_module.py`

The DNS module used dnspython and the configured lab resolver to collect and parse A, AAAA, MX, TXT, NS, SOA, CAA and selected SRV records.

SPF and DMARC policies were extracted from TXT responses.

The module performed DNS-name scope checks and stored structured findings in shared state.

DNS responses were treated as naming and configuration evidence rather than proof of service availability.

### 5.2 Subdomain discovery

**Module:** `modules/subdomain_module.py`

The module combined local wordlist candidates, hostname permutations and the supplied offline Subfinder fixture.

Candidate hostnames were checked against scope and validated through DNS.

Random control names were used to detect wildcard DNS behavior. Candidates matching the wildcard address were filtered before inclusion in the validated host inventory.

Live Subfinder providers were not used because no approved sources were configured.

### 5.3 Port and service scanning

**Module:** `modules/portscan_module.py`

The module used Nmap through a bounded subprocess wrapper to perform TCP connect scanning and service/version detection.

Only individually discovered and authorized IPv4 addresses were scanned.

The wrapper parsed Nmap XML output and recorded:

- Open TCP ports.
- Service names.
- Product and version information.
- Detection methods.
- Nmap confidence values.
- IP endpoint evidence.

Repeated IP addresses were scanned once, while associated hostname records were preserved separately.

Port-table labels were distinguished from probed service fingerprints.

### 5.4 HTTP fingerprinting

**Module:** `modules/http_fingerprint.py`

The custom HTTP client inspected server headers, framework declarations, cookies, HTML generator metadata, asset references and public metadata paths.

Connections were restricted to known in-scope web endpoints. Redirect and external-reference checks were applied before further requests.

The module used bounded timeouts and request pacing.

HTTPS certificate verification failures were recorded without disabling verification in the HTTP client.

### 5.5 TLS certificate inspection

**Module:** `modules/tls_module.py`

The TLS module used Python SSL and cryptography libraries to retrieve and parse X.509 certificates from discovered TLS candidates.

It collected certificate identities, SAN entries, validity dates, signature information, fingerprints, negotiated protocols and cipher information.

Certificate collection was performed without trust verification for inspection purposes.

External SAN references were blocked, while in-scope SAN names were retained as evidence without automatically establishing their reachability.

### 5.6 Correlation and reporting

**Components:**

- `core/state.py`
- `core/correlation.py`
- `output/attack_surface.py`

Shared state normalized and deduplicated findings while preserving evidence sources and conflicting values.

The correlation engine enriched hostname-based asset records using DNS, portscan, HTTP and TLS observations.

Shared IP addresses and certificate relationships were retained without automatically merging distinct virtual hosts.

The output generator produced the structured JSON map, the human-readable Markdown map and heuristic priority scores.

## 6. Errors, Confidence and Uncertainty

### 6.1 Execution status

| Module | Status |
| --- | --- |
| dns | Success |
| subdomain | Success |
| portscan | Success |
| http | Success |
| tls | Success |

All modules completed without an orchestrator-level failure.

However, successful module completion does not mean that every individual network request succeeded.

### 6.2 HTTP certificate verification errors

Three HTTPS requests failed certificate verification:

```text
https://cartograph.example:443/
https://portal.cartograph.example:443/
https://www.cartograph.example:443/
```

The recorded error was:

```text
CERTIFICATE_VERIFY_FAILED
unable to get local issuer certificate
```

The HTTP module could not complete its normal HTTPS application inspection for these endpoints.

The TLS module subsequently collected their certificates through inspection connections without trust verification.

The overall run was therefore marked:

```text
partial: true
```

The error establishes that certificate verification failed in the reconnaissance environment. It does not independently establish whether the cause was an incomplete server certificate chain, a missing lab CA trust anchor or another trust configuration issue.

### 6.3 Confidence interpretation

| Confidence | Interpretation |
| --- | --- |
| Confirmed | Strong observed evidence within the relevant detection method |
| High | Direct evidence such as a successfully collected certificate |
| Declared | Information supplied by the target through headers or metadata |
| Medium | Supported but not independently established evidence |
| Suspected | Inference requiring additional confirmation |
| Unknown | Insufficient evidence for reliable identification |

Aggregate asset confidence must not override the confidence of individual findings.

For example, the portal has confirmed network-service observations, but its Django version remains declared and its Python runtime remains suspected.

Likewise, an open port may be confirmed while its application identity remains unknown.

## 7. Limitations and Residual Risks

### 7.1 Reconnaissance limitations

This assessment represents a point-in-time, unauthenticated view from the authorized lab workstation.

The following were not established:

- Complete coverage of every possible subdomain.
- UDP service availability.
- Authenticated application functionality.
- Actual installed software package inventories.
- Vendor security patch and backport status.
- Confirmed vulnerability exploitability.
- Production network exposure or business ownership.
- Comprehensive TLS protocol and cipher support.
- Full certificate chain trust.
- The identity of services behind TCP ports 3000 and 3001.
- The reachability of internal-mgmt.cartograph.example.
- The reachability of the declared SIP service.
- The presence or absence of additional self-signed TLS services.

Missing findings must not be interpreted as proof that an asset or vulnerability does not exist.

### 7.2 Third-party limitations

Nmap's fingerprints depend on its service probes and fingerprint database. Version strings may be incomplete, misleading or affected by proxies and customized banners.

Subfinder depends on provider coverage and data freshness. This run used an offline fixture instead of live provider results.

The DNS module depends on the configured resolver and its handling of DNS responses, aliases and wildcard behavior.

Python SSL and cryptography libraries are trusted to implement TLS and X.509 parsing correctly.

The scope guard constrains application-level decisions but is not an independent network sandbox.

### 7.3 Technology age and vulnerability status

The oldest comparable technology identified by the tool was:

```text
nginx/1.18.0
```

The offline release-date database associated this version with 2020-04-21.

The tool could not match the complete OpenSSH version string `8.9p1 Ubuntu 3ubuntu0.15` to its available release-date database.

Consequently, nginx 1.18.0 is the oldest known release among the comparable versions, not necessarily the oldest installed software component.

Software age alone does not establish vulnerability. Version declarations must be validated against actual package information and vendor security advisories during the next authorized phase.

### 7.4 Remaining uncertainty

The principal unresolved issues are the actual identity of services on ports 3000 and 3001, the status of the certificate-disclosed management hostname and the HTTPS trust failures.

The tool's five-module execution completed, but these uncertainties prevent the assessment from being described as a complete representation of the target environment.

## 8. Appendix — Findings and Evidence Index

The following index links the findings to the modules that produced them.

| ID | Finding | Source module or component | Evidence reference |
| --- | --- | --- | --- |
| F-01 | Root IPv4 address 127.40.0.10 | dns | A record |
| F-02 | IPv6 loopback address ::1 | dns | AAAA record |
| F-03 | Primary nameserver ns1 | dns | NS and SOA records |
| F-04 | Mail exchanger mail.cartograph.example | dns | MX record, priority 10 |
| F-05 | SPF include and -all policy | dns | TXT record |
| F-06 | DMARC monitoring policy | dns | _dmarc TXT record |
| F-07 | SOA configuration | dns | SOA record and serial 2026040101 |
| F-08 | CAA authorization for letsencrypt.org | dns | CAA record |
| F-09 | Autodiscover service declaration | dns | SRV record targeting portal:443 |
| F-10 | SIP service declaration | dns | SRV record targeting sip:5060 |
| F-11 | Wildcard DNS address 127.40.0.70 | subdomain | Random control DNS queries |
| F-12 | 49 wildcard candidates filtered | subdomain | Execution log |
| F-13 | admin hostname and address | subdomain | DNS validation |
| F-14 | internal-svc hostname and address | subdomain | DNS validation |
| F-15 | api hostname and address | subdomain | Wordlist and offline fixture, DNS validation |
| F-16 | portal hostname and address | dns, subdomain | SRV target, offline fixture and DNS validation |
| F-17 | mail hostname and address | dns, subdomain | MX target, offline fixture and DNS validation |
| F-18 | ns1 hostname and address | dns, subdomain | NS/SOA references and DNS validation |
| F-19 | www hostname and address | subdomain | Wordlist and offline fixture, DNS validation |
| F-20 | Offline Subfinder fixture usage | subdomain | Execution log |
| F-21 | Complete observed TCP port inventory | portscan | Nmap XML-derived service records |
| F-22 | OpenSSH 8.9p1 Ubuntu 3ubuntu0.15 | portscan | Probed service fingerprints |
| F-23 | nginx 1.18.0 service fingerprints | portscan | Probed service fingerprints |
| F-24 | Open TCP port 3000, unknown application | portscan | Port-table label ppp, confidence 3 |
| F-25 | Open TCP port 3001, unknown application | portscan | Port-table label nessus, confidence 3 |
| F-26 | Management HTTP endpoint on port 54321 | portscan, http | Open port, service fingerprint and HTTP content |
| F-27 | Management console identification | http | Application response content |
| F-28 | Internal tooling endpoint identification | http | Application response content |
| F-29 | nginx 1.18.0 HTTP declarations | http | Server headers |
| F-30 | Django 3.2.18 declaration | http | X-Powered-By and HTML generator |
| F-31 | Framework-related cookie | http | csrftoken cookie |
| F-32 | Suspected Python runtime | http | Django framework inference |
| F-33 | Public robots.txt content | http | Root and www HTTP responses |
| F-34 | Public security.txt content | http | Root and www HTTP responses |
| F-35 | Generic responses at metadata paths | http | Admin, internal-svc and mail responses |
| F-36 | External CDN reference | http, scope | HTML asset reference and blocked action |
| F-37 | Three TLS certificate observations | tls | TLS handshakes and X.509 records |
| F-38 | Certificate subject, issuer and validity | tls | Parsed X.509 fields |
| F-39 | Certificate signature and fingerprint | tls | Parsed X.509 fields |
| F-40 | TLS 1.2 and TLS 1.3 observations | tls | Protocol inspection |
| F-41 | Negotiated TLS cipher | tls | TLS_AES_256_GCM_SHA384 |
| F-42 | Certificate SAN inventory | tls | X.509 SAN extension |
| F-43 | internal-mgmt hostname reference | tls | Certificate SAN |
| F-44 | External certificate SAN | tls, scope | assets.partner-cdn.test blocked |
| F-45 | No observed self-signed indicator | tls | Subject and issuer comparison |
| F-46 | IPv6 loopback scan exclusion | scope, portscan | Blocked network action |
| F-47 | Three HTTPS verification failures | http | Error records and execution log |
| F-48 | Shared root and www IPv4 address | correlation | Correlated IP relationships |
| F-49 | 13 correlated in-scope records | correlation | Generated asset inventory |
| F-50 | Five highest-priority targets | attack_surface | Priority scores and reasons |
| F-51 | Partial result status | attack_surface | Run metadata and error records |
| F-52 | Oldest comparable technology release | recon.py | Offline release-date lookup |
| F-53 | Successful execution of five modules | orchestrator | Execution history |

### 8.1 Source artifacts

| Reference | File | Purpose |
| --- | --- | --- |
| E-01 | attack_surface.json | Structured findings, evidence, confidence and run metadata |
| E-02 | attack_surface.md | Human-readable inventory and generated priorities |
| E-03 | cartograph-full-run.log | Timestamped execution history, scope decisions and diagnostic messages |

### 8.2 Full-run result values

```text
admin.cartograph.example:54321
nginx/1.18.0
13
```

These values summarize the generated priority result, oldest comparable technology release and total correlated in-scope asset records.

They do not represent confirmed vulnerabilities.

## 9. Conclusion

The Cartographer successfully completed its five-module reconnaissance pipeline and produced a structured attack surface map of the authorized Cartograph environment.

The assessment identified management and internal tooling endpoints, collected service and application fingerprints, detected wildcard DNS behavior, recorded certificate relationships and rejected observed out-of-scope references.

The management endpoint on port 54321 is the strongest candidate for the next vulnerability-analysis phase.

However, the HTTPS verification failures, unidentified services and certificate-only hostname demonstrate that the resulting map remains incomplete.

The report distinguishes direct observations, target declarations and analytical inferences so that the red team can prioritize further work without treating uncertain evidence as established fact.

The map is not the territory.

---
