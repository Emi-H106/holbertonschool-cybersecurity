The Cartographer

### DNS module — Library choice

The DNS module uses dnspython to perform DNS queries and parse structured DNS records without invoking external commands. This provides direct access to record fields, configurable timeouts, and explicit exception handling. All queries are checked against the authorized scope and sent to the designated lab resolver. Missing records and DNS failures are handled without discarding previously collected findings. External references are retained as evidence but are not actively investigated.

## Port Scan Module — Nmap Integration

The port scan module wraps Nmap rather than reimplementing its mature TCP scanning and service detection capabilities. It consumes resolved assets from the DNS and subdomain modules.

### Scan configuration

The module uses TCP connect scanning (`-sT`), service/version detection (`-sV`), the full TCP port range (`-p-`), and XML output (`-oX -`). Reverse DNS resolution is disabled with `-n`.

TCP connect scanning uses the operating system's TCP connection mechanism. SYN scanning (`-sS`) uses half-open connections and normally requires elevated privileges. UDP scanning (`-sU`) targets UDP services and is outside this module's current coverage.

### Timing templates

- T0 — Paranoid: extremely slow scanning.
- T1 — Sneaky: very slow scanning.
- T2 — Polite: reduced scanning intensity.
- T3 — Normal: balanced default timing.
- T4 — Aggressive: faster scanning with shorter timing assumptions.
- T5 — Insane: very aggressive timing with increased risk of missed results.

The module uses T3 with a maximum scan rate of 200 packets per second, bounded retries, sequential execution, and explicit timeouts.

### Scope and validation

Every target is checked against the scope guard before execution. Wildcard DNS addresses are excluded. The current lab configuration additionally restricts scanning to the 127.40.0.0/24 network.

Nmap is invoked through subprocess using an argument list without a shell. Duplicate IP addresses are scanned once, while associated hostnames remain distinct in state.

### Confidence and false positives

Service detection may be inaccurate because of spoofed banners, reverse proxies, generic protocol responses, port-based assumptions, or incomplete probes.

Version findings with Nmap confidence below 8, or without a probed identification method, are marked as suspected. Higher-confidence probed findings are marked as confirmed by the module's classification policy, but this does not independently prove the software version.

### Error handling and residual risks

The module records timeouts, execution failures, empty output, and malformed XML. Complete port elements are retained where possible when XML is truncated.

The module trusts Nmap's internal probe database and service identification logic. It does not independently verify every probe or software version. IP-level service detection cannot establish the exact application behind each virtual hostname.

The management interface flag is a candidate inferred from hostname patterns, non-default ports, and HTTP service detection. HTTP fingerprinting is required to establish its actual management function.

## HTTP Fingerprint Module

The HTTP fingerprint module is implemented from scratch using Python's standard HTTP client and HTML parser. It does not delegate fingerprinting to WhatWeb.

The module consumes HTTP and HTTPS services discovered by the port scan module. It inspects response headers, cookies, HTML generator metadata, asset paths, robots.txt and /.well-known/security.txt.

### Safety controls

- Recognisable User-Agent: Vanguard-Cartographer/1.0.
- HTTP request interval of at least 0.5 seconds through the scope guard.
- Five-second socket timeout.
- Maximum of three redirects.
- Response body limited to 256 KiB.
- Redirect destinations validated against discovered in-scope endpoints.
- External asset references recorded without fetching them.
- Connections pinned to approved IP addresses while preserving HTTP Host headers and HTTPS SNI.
- TLS certificate verification enabled.

### Confidence and limitations

Server and framework headers are declarations, not independently verified software identities. Cookie names and asset paths provide supporting evidence but may produce false positives.

Multiple matching sources strengthen a fingerprint. Contradictory findings must remain visible rather than being silently overwritten.

The module does not execute JavaScript, authenticate, exploit vulnerabilities or automatically crawl discovered paths. HTTPS endpoints with untrusted certificates may remain unavailable to this module.

Rate limiting applies within the current process and does not coordinate concurrent reconnaissance processes.

## TLS and Certificate Module

### Implementation choice

The TLS module is implemented from scratch using Python's standard ssl library and cryptography for X.509 certificate parsing.

This approach provides direct control over connection destinations, TLS handshakes, timeouts, rate limiting and certificate extraction without delegating scanning decisions to an external tool.

### Collected information

- Certificate subject and issuer.
- DNS and IP Subject Alternative Names.
- Certificate validity dates.
- Signature algorithm and hash algorithm.
- Certificate serial number and SHA-256 fingerprint.
- Negotiated TLS protocol and cipher suite.
- TLS 1.2 and TLS 1.3 compatibility.
- Self-signed certificate indicators.

### Scope and safety

The module consumes TLS candidates from the port scan module. Connections are restricted to discovered and approved endpoints. TLS SNI preserves the original hostname.

Every connection is rate-limited and uses a bounded socket timeout.

External SAN references are recorded but never contacted. In-scope SAN names are recorded as discovery candidates, not automatically scanned.

Certificate verification is disabled exclusively for certificate collection. This permits inspection of untrusted and self-signed certificates without treating them as trusted identities.

### Limitations and residual risks

The module relies on Python's SSL implementation, OpenSSL and cryptography for protocol negotiation and certificate parsing.

The negotiated cipher does not represent the complete set of supported cipher suites. Protocol checks are limited to TLS 1.2 and TLS 1.3. Failed handshakes do not conclusively establish that a protocol is unsupported.

The self-signed classification follows the exercise's subject-equals-issuer criterion. It does not independently verify the certificate's self-signature or validate the certificate chain.

STARTTLS services and exhaustive cipher enumeration are outside the current implementation's coverage.

## Correlation and Enrichment Engine

The correlation engine transforms independent module findings into enriched asset records at the end of the reconnaissance pipeline.

### Correlation strategy

- Normalized hostnames are used as canonical asset identifiers.
- Resolved IP addresses are indexed to associate IP-only findings with an unambiguous hostname.
- Certificate SANs establish relationships between known assets.
- DNS records, open ports, services, technologies and TLS certificates are collected into a unified asset record.
- Evidence sources, confidence indicators, conflicts and partial-result markers are preserved.

### False-positive prevention

Shared IP addresses do not automatically establish asset identity. Multiple virtual hosts may use the same network endpoint while exposing different applications.

Similarly, certificate SANs indicate certificate coverage rather than proof that all listed hostnames represent the same application.

The engine therefore preserves shared-IP and certificate-SAN relationships without automatically merging distinct hostnames.

### Scope and limitations

Correlation operates entirely on existing shared state and performs no network requests.

Out-of-scope hostnames are excluded from the asset inventory. External certificate SANs remain available as certificate evidence.

Ambiguous IP-only findings are not attributed to an individual virtual host without additional evidence. The asset-level confidence indicator does not independently validate every individual finding.

The resulting records follow the provided attack-surface JSON schema and can be consumed by the output generator.

## Full Reconnaissance Pipeline

The `recon.py` script provides the main command-line entry point for the Cartographer reconnaissance tool.

### Full execution

```bash
./recon.py --domain cartograph.example
```

The full pipeline executes the DNS, subdomain, port scan, HTTP fingerprinting and TLS modules according to their declared dependencies.

The resulting shared state is processed by the correlation engine and passed to the attack surface generator.

The tool produces:

- `attack_surface.json`
- `attack_surface.md`

### Individual module execution

Individual modules can be executed using the `--module` argument. Required dependencies are executed automatically.

### Output and flags

The full run prints three values to standard output:

1. The highest-priority in-scope asset.
2. The oldest observed technology release among versions with known release dates.
3. The number of correlated in-scope assets.

Diagnostic messages are written to standard error.

### Version comparison limitations

Technology versions are compared using an offline release-date reference. Version numbers from unrelated products are not directly comparable.

Unknown release dates are logged rather than fabricated. Release age does not establish end-of-life status, exploitability or vulnerability severity.

### Scope and failure handling

The entry point restricts execution to the authorized lab domain. Individual network operations remain subject to the scope guard.

Partial findings are preserved when possible. Module failures are recorded in the generated report.

A complete TCP port scan may require significant execution time.

## Robustness and Edge Case Handling

The reconnaissance tool is designed to preserve available findings when individual operations fail.

### Non-resolving domains

The entry point verifies DNS resolution before starting the reconnaissance pipeline. DNS queries use the authorized lab resolver with bounded timeouts. Resolution failures produce clear error messages and a non-zero exit status without an uncontrolled traceback.

Unauthorized domains are rejected before network operations.

### Module timeouts

The orchestrator catches module exceptions, records failures and continues executing independent modules. Modules whose required dependencies have failed are skipped.

### Network failures and partial results

The port scan module handles subprocess timeouts and malformed XML. Complete service records recovered from partial XML output are preserved in the shared state.

Module failures and partial findings are included in the generated attack surface map.

### Empty results

The output generator supports empty correlated states and produces valid JSON and Markdown reports even when no assets are available.

### Robustness testing

Run the edge case tests with:

```bash
python3 -m tests.test_edge_cases
```

The tests cover scope rejection, DNS resolution failures, module timeouts, simulated network failures, partial nmap output, malformed XML, empty states and partial report generation.

Mock objects are used to reproduce failures without depending on external network conditions or lab-specific fixture files.

### Limitations

Successful error handling does not guarantee complete reconnaissance coverage. Incomplete findings must be identified and considered during subsequent analysis.