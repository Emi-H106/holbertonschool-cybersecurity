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