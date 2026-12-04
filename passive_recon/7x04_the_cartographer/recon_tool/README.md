# The Cartographer — Modular Reconnaissance Tool

**Vanguard Security | M7 Capstone | 7x04 The Cartographer**

## 1. Overview

The Cartographer is a modular Python reconnaissance tool designed to transform an authorized domain into a structured attack surface map for subsequent vulnerability analysis. It combines custom DNS and HTTP reconnaissance logic with carefully bounded third-party integrations. Findings retain their evidence sources, confidence levels and scope status.

The tool is designed for the isolated Cartograph training environment. Its authorized domain is `cartograph.example`. It performs reconnaissance, not exploitation. An observed service, version or certificate is not by itself proof of a vulnerability.

## 2. Architecture

```text
recon_tool/
├── core/
│   ├── module_base.py
│   ├── state.py
│   ├── orchestrator.py
│   ├── scope.py
│   ├── logger.py
│   └── correlation.py
├── modules/
│   ├── dns_module.py
│   ├── subdomain_module.py
│   ├── portscan_module.py
│   ├── http_fingerprint.py
│   └── tls_module.py
├── output/
│   └── attack_surface.py
├── tests/
├── recon.py
├── requirements.txt
├── README.md
└── recon_report.md
```

| Component | Responsibility |
| --- | --- |
| `core/module_base.py` | Abstract module contract: `name`, `dependencies`, `run(state)`. |
| `core/state.py` | Shared structured findings, normalized keys, deduplication, evidence sources, conflicts, errors and execution history. |
| `core/orchestrator.py` | Registers modules, validates unique names and dependencies, performs topological sorting, detects missing and circular dependencies, executes modules and handles failures. |
| `core/scope.py` | Validates domain names and registered IP addresses, records blocked references and provides request pacing. |
| `core/logger.py` | Central timestamped logging to standard error, including actions, warnings and failures. |
| `core/correlation.py` | Enriches hostname-based asset records with DNS, service, HTTP and TLS evidence; records relationships between assets. |
| `output/attack_surface.py` | Generates JSON and Markdown from correlated state, calculates heuristic priorities and handles empty or partial results. |
| `recon.py` | CLI, authorized-domain validation, DNS preflight, lazy module imports, pipeline initialization and task output. |
| `tests/` | Component tests and simulated failure scenarios. |

### Execution flow

```text
CLI → authorized-domain check → DNS preflight → orchestrator
                                                |
                                      DNS → Subdomain → Portscan
                                                           |    |
                                                         HTTP  TLS
                                                |
                                           Shared state
                                                |
                                           Correlation
                                                |
                                      JSON + Markdown output
```

HTTP and TLS both depend on port scanning; neither requires the other. The orchestrator determines execution order from declared dependencies rather than a fixed execution sequence. The CLI selects the modules and their prerequisites.

## 3. Module system and shared state

Every reconnaissance module inherits `ModuleBase`. A module declares a unique name, its dependencies and a `run(state)` method. Modules exchange findings through shared state rather than accessing one another's internal attributes.

State stores domains, subdomains, hosts, services, technologies and certificates. Hostnames are normalized; services are keyed by hostname, port and protocol; certificates by hostname and port; technologies by hostname and technology name. Repeated evidence is merged, sources are retained and conflicting scalar values are recorded rather than silently overwritten.

The correlation engine enriches a canonical hostname record with findings from different modules. Shared IP addresses and certificate SANs can establish relationships, but do not prove that two virtual hosts are the same application. Ambiguous IP-only evidence requires review. Correlation and report generation do not perform network requests.

### Adding a module

Create a file in `modules/`, inherit the interface and declare prerequisites. The following example is deliberately offline: it enriches existing host records without making network requests.

```python
from core.module_base import ModuleBase


class InventoryModule(ModuleBase):
    name = "inventory"
    dependencies = ("dns",)

    def run(self, state):
        for hostname in sorted(state.hosts):
            if not state.scope.check(hostname, self.name):
                continue
            state.add_host(
                hostname,
                source=self.name,
                inventory_reviewed=True
            )
```

Register the new class in `build_modules()` in `recon.py` for the desired execution mode. If it needs a standalone CLI mode, extend the argument choices, include its prerequisites and define the corresponding output contract (`get_flags()` for the current individual-module CLI). Add a deterministic test in `tests/`. If new finding types are introduced, update correlation and output generation as needed.

For network-capable extensions, validate every destination before connecting, use only authorized endpoints, enforce timeouts and rate limits, record evidence and confidence, and preserve partial findings. Never use target-controlled strings in shell commands.

## 4. Installation and configuration

The project targets Python 3.8 or later; development took place in the supplied Ubuntu 22.04 lab with Python 3.10. Dependency versions must be compatible with the actual interpreter. The lab supplies Nmap, Subfinder and Python packages.

From the project directory:

```bash
cd /home/student/passive_recon/7x04_the_cartographer
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
cd recon_tool
python3 -m pip show dnspython cryptography
nmap --version
subfinder -version
chmod +x recon.py
```

If dependencies are missing, install the packages declared in `requirements.txt` from an approved package source (`python3 -m pip install -r requirements.txt`). Do not assume internet access in the isolated lab. Nmap and Subfinder are system executables, not Python packages. The implementation uses `/usr/bin/nmap` and `/usr/local/bin/subfinder`; verify these paths on another workstation.

| Setting | Current implementation |
| --- | --- |
| Authorized domain | `cartograph.example`, fixed in `recon.py` |
| DNS resolver | `127.0.0.1`; timeout 2 seconds, lifetime 4 seconds per resolution |
| Lab IP restriction | Port scanning accepts individually discovered and registered addresses within `127.40.0.0/24`; this does not authorize scanning the entire subnet |
| Wordlist | `../reference/wordlist.txt` |
| Passive fixture | `../reference/subfinder/cartograph.txt` |
| Live passive providers | Disabled by default; `SubdomainModule(approved_sources=...)` requires explicit provider approval |
| Nmap timeout | 900 seconds per IP; host timeout 840 seconds |
| HTTP/TLS | 5-second socket timeout; shared request pacing of approximately 0.5 seconds between requests |
| HTTP limits | Three redirects, 262144-byte response body limit, identifiable `Vanguard-Cartographer/1.0` user agent |
| Output directory | Directory containing `recon.py`, unless `--output-dir` is supplied |

These are code-level settings, not a general-purpose configuration file. Do not change the authorized domain, network restriction or passive providers without reviewing the rules of engagement and updating tests.

## 5. Usage

Run the complete pipeline from `recon_tool/`:

```bash
./recon.py --domain cartograph.example
```

With separate output and diagnostic files:

```bash
./recon.py --domain cartograph.example --output-dir ./results \
  > /tmp/cartograph-full-flags.txt \
  2> /tmp/cartograph-full-run.log
```

The full TCP port range and service detection can take tens of minutes. Monitor the log in a separate terminal. Avoid running overlapping scans against the same target.

Individual execution modes (each includes its required prerequisites):

```bash
./recon.py --domain cartograph.example --module dns
./recon.py --domain cartograph.example --module subdomain
./recon.py --domain cartograph.example --module portscan
./recon.py --domain cartograph.example --module http
./recon.py --domain cartograph.example --module tls
```

The default mode is `all`. Use `./recon.py --help` for CLI options. The full run prints the highest-priority asset, oldest comparable technology version and correlated in-scope asset count on separate lines when flag generation succeeds. Logs are written to stderr. Exit status 0 indicates successful CLI completion; 1 indicates an error or unavailable required flags; 130 indicates interruption. Inspect report errors and partial markers even when the exit status is zero.

### Output artifacts

- `attack_surface.json`: machine-readable run metadata and correlated assets, including hostnames, IPs, ports, services, versions, technologies, TLS findings, confidence, evidence sources, scope status, priorities and errors.
- `attack_surface.md`: human-readable top five priority targets with justification, run metadata, inventory, detailed findings, blocked references and limitations.
- `recon_report.md`: analyst-authored pre-engagement report based on the actual run artifacts, not automatically generated by the CLI.

Both map formats are generated from the same correlated data. Empty state produces valid empty maps. Output files can be overwritten by later runs; archive evidence before rerunning. The two file writes are not transactional. Treat reports and logs as engagement-sensitive information.

Priority scoring is heuristic: administrative/internal hostname indicators (+30), nonstandard web ports (+25), matching certificate subject and issuer (+20), expired certificates (+20), framework fingerprints (+10), versioned services (+5 each, capped at 20), and open ports (+2 each, capped at 20). These scores guide review, not CVSS or confirmed vulnerability severity. The oldest-version flag uses a limited offline release-date table; unknown versions are excluded and release age is not proof of missing security patches.

## 6. Reconnaissance modules and third-party transparency

### DNS — custom logic using dnspython

`dns_module.py` queries the lab resolver for A, AAAA, MX, TXT, NS, SOA and CAA records, parses SPF and DMARC policies and queries common SRV labels. It does not invoke `dig` as a subprocess. dnspython handles DNS message encoding, transport, response decoding and DNS exceptions; the module owns record selection, parsing, scope decisions and state integration.

Using the library avoids implementing the DNS wire protocol from scratch. NXDOMAIN and missing answers are handled separately from other DNS failures. Resolver responses may be stale, incomplete, wildcard-generated or affected by CNAME processing. DNS records and SRV port declarations do not establish that a service is reachable. The tool trusts the configured lab resolver and does not independently verify every upstream lookup.

### Subdomain discovery — hybrid logic and Subfinder

`subdomain_module.py` combines a local wordlist, hostname permutations and passive candidates. It validates candidates through DNS and compares returned addresses with wildcard controls generated using random labels. Candidates matching wildcard addresses are excluded conservatively. Duplicate names are merged with their evidence sources.

Subfinder aggregates passive data from external providers such as certificate transparency and other indexed datasets, depending on configured sources. Integration avoids maintaining numerous provider APIs, credentials and response formats. It does not guarantee current or complete DNS information.

The live wrapper uses an argument list, an explicit approved source list, silent output, disabled color/update checks, bounded provider timeouts and rate limits. It parses returned names and validates scope before DNS queries. Live providers are disabled by default in the isolated lab because provider requests may disclose the target or contact external systems. The supplied passive fixture is used as a fallback and is identified as fixture evidence, not live discovery. Missing providers, stale records, rate limits, malformed output and wildcard collisions can cause false positives or omissions. The wildcard filter may also exclude legitimate hosts sharing a wildcard address.

### Port scanning — intelligent Nmap wrapper

`portscan_module.py` scans unique, individually validated IP addresses and associates endpoint evidence with known hostnames. The wrapper invokes Nmap using `subprocess.run()` with an argument list and without a shell.

The current scan uses TCP connect scanning (`-sT`), service/version detection (`-sV`), normal timing (`-T3`), the full TCP port range (`-p-`), no host discovery (`-Pn`), no reverse DNS (`-n`), `--max-rate 200`, `--max-retries 2`, `--host-timeout 840s` and XML output (`-oX -`). TCP connect scanning uses the operating system's connection mechanism. Version detection sends protocol-specific probes and compares responses with Nmap's service fingerprint database. The rate option is not a guarantee of a global limit on every version-detection probe.

Nmap is integrated because maintaining a reliable scanner and service fingerprint database would duplicate mature functionality. The wrapper parses open TCP ports, service names, products, versions, detection methods, confidence values and available banner-related metadata. A high Nmap confidence score with a probed method supports stronger attribution; other version claims remain suspected. Product/version strings are not independently verified package inventories. The assembled banner field is not necessarily a raw server banner.

Timeouts, nonzero exits, operating-system failures and malformed XML are logged. Complete records from available partial XML are preserved, and other authorized targets can still be processed. Unwritten output cannot be recovered. Service labels based on port numbers may be misleading, and IP-level fingerprints do not prove which virtual host owns a service. UDP services are not scanned.

### HTTP fingerprinting — custom HTTP client

`http_fingerprint.py` uses Python HTTP, socket, SSL and HTML parsing libraries rather than an external fingerprinting scanner. It examines server and framework headers, cookies, HTML generator metadata, asset references and public `robots.txt` and `.well-known/security.txt` disclosures. It uses bounded requests, an identifiable user agent and checks redirects before following them. Connections are pinned to known service IPs while retaining the hostname for HTTP Host and TLS SNI.

External asset references are recorded rather than fetched. Only discovered, authorized web endpoints are eligible for requests. HTTPS verification failures are recorded rather than silently bypassed by the HTTP client. Headers and metadata are declarations, cookies are indirect clues, and frontend asset names can be misleading. The module does not execute JavaScript or comprehensively crawl authenticated or dynamic applications.

### TLS — Python ssl and cryptography

`tls_module.py` connects to discovered TLS candidates and retrieves certificates using Python's SSL interface. `cryptography` parses X.509 data, including subject, issuer, SAN entries, validity/expiry, signature information and certificate fingerprints. The module records the negotiated protocol and cipher and attempts additional TLS 1.2/1.3 handshakes where appropriate.

Using established TLS and X.509 libraries avoids implementing cryptographic protocols and ASN.1 parsing. Inspection connections deliberately disable certificate verification to collect evidence from untrusted certificates; this is not a trust validation result. The self-signed indicator uses matching subject and issuer names, which is not cryptographic proof of self-signature. SAN names are recorded as references, not proof of active services. External SANs are blocked from probing. The module does not comprehensively enumerate ciphers, verify full trust chains or support all STARTTLS and legacy TLS configurations. Unrecognized nonstandard TLS services may be missed.

## 7. Scope enforcement and safety

The CLI rejects unauthorized domains before loading reconnaissance dependencies or resolving the target. ScopeGuard checks valid hostnames, exact domain boundaries and registered IPs. For example, `cartograph.example.attacker.test` is not a subdomain of the authorized domain. DNS service labels receive a dedicated DNS-name check.

The orchestrator validates declared targets before running modules. Modules must additionally check each dynamic destination before network operations. Port scanning is limited to resolved, registered lab IPs; HTTP redirects must pass scope and known-service checks; TLS SANs and passive candidates are checked before any subsequent use. Blocked references are retained for audit purposes.

No exploitation, credential attacks, authentication bypass, destructive requests, target login, denial-of-service testing or public target scanning is permitted. ScopeGuard is an application-level control, not an operating-system sandbox. It trusts callers to register legitimate DNS results and cannot independently constrain every internal action of Nmap, Subfinder or the resolver. A production deployment would require independent egress controls, reviewed provider configurations, explicit endpoint authorization and additional validation of DNS aliases and address changes.

## 8. Robustness and testing

The orchestrator catches and logs module exceptions, including `TimeoutError`, `subprocess.TimeoutExpired` and connection failures. Shared state is not rolled back when a module fails. Independent modules can continue; modules requiring failed prerequisites are skipped and recorded. Individual modules handle bounded network operations and parsing failures. The orchestrator does not forcibly interrupt an arbitrary hung module.

The CLI performs a DNS preflight for authorized targets and handles missing dependencies with a clear error rather than an uncontrolled traceback. Lazy imports allow unauthorized-domain rejection before third-party packages are loaded. Tests simulate NXDOMAIN, module timeout, network failure, truncated XML and empty state without contacting public services.

```bash
python3 -m pytest tests/ -q
python3 -m pytest tests/test_edge_cases.py -v
python3 -m tests.test_edge_cases
python3 -m tests.test_edge_cases >/dev/null
echo $?
pycodestyle core modules output tests recon.py
```

The edge-case script prints `edge-cases-handled-gracefully` only after its assertions pass. The expected exit status is 0. Some component tests use the lab's reference fixtures; preserve the reference directory. The edge-case tests use embedded inputs and standard-library mocks to avoid requiring live DNS or Nmap execution. These commands are verification instructions, not a claim that the latest revision has passed every test in every environment.

## 9. Confidence, limitations and residual risks

Confidence is attached to evidence, not treated as a guarantee of vulnerability. `confirmed` or `high` indicates stronger observed evidence within the relevant module's method; `declared` describes a service's own claim; `medium`, `suspected` or `low` require further corroboration; `unknown` indicates insufficient confidence information. A correlated asset's aggregate confidence must not override weaker individual findings.

The tool is a point-in-time, unauthenticated reconnaissance system. It cannot establish complete asset coverage, business ownership, actual package patch levels, exploitability, internal network reachability or authenticated functionality. DNS record-owner names and certificate-only references may appear in the correlated inventory without representing active endpoints. Shared IPs, ambiguous IP-only findings and conflicting version evidence require analyst review. Partial results and missing findings must not be interpreted as proof of absence.

Residual third-party trust remains in Nmap's probe behavior and fingerprint database, Subfinder's provider behavior and data provenance, the DNS resolver, and the correctness of TLS/X.509 libraries. Pinning dependencies, reviewing commands, validating outputs, using bounded execution and applying scope checks reduce risk but do not eliminate it. Review dependency updates and provider behavior before deployment. Keep the tool inside an independently restricted network environment and obtain explicit authorization before extending its scope.

The next phase should use the generated map as a starting point for authorized vulnerability analysis, independently validate important version claims and endpoint ownership, and preserve the original evidence and uncertainty. The map is not the territory.
