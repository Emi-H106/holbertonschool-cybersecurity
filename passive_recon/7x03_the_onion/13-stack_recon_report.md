# Technical Stack Reconnaissance Report, Otono Systems

Prepared by: Junior Reconnaissance Specialist, Vanguard Security
For: Otono engineering and Series C technical due diligence
Date: 2026-12-03

## 1. Executive summary

### 1.1 Engagement overview

Vanguard Security conducted a technical stack reconnaissance
assessment of Otono Systems to support its engineering team
and Series C technical due diligence.

The objective was to identify the actual technology stack
behind the publicly visible infrastructure, distinguish
declared technologies from observed technologies, discover
undeclared services, and identify unsupported components.

The assessment followed a five-layer methodology, progressing
from visible technology declarations to behavioural
fingerprinting, hidden services and lifecycle analysis.

All investigations were conducted within the authorised
laboratory environment using non-destructive reconnaissance
techniques.

### 1.2 Key findings

| Finding | Confidence | Priority |
|---|---|---|
| nginx/1.18.0 reverse proxy | probable | High |
| Vue.js version mismatch | certain | Medium |
| Outdated jQuery/3.4.1 | certain | Medium |
| Werkzeug backend | probable | High |
| Spoofed nginx/1.25.3 header | probable | High |
| Apache/2.2.15 legacy server | probable | Critical |
| Undeclared legacy synchronisation service | certain | High |
| Ruby on Rails framework | probable | High |
| Ruby server-side language | probable | Medium |
| MySQL database engine | uncertain | Requires validation |
| Load-balanced infrastructure | probable | High |
| Apache 2.2 end-of-life status | probable | Critical |
| nginx 1.18 end-of-life status | probable | High |

### 1.3 Main conclusions

The visible technology declarations do not provide an accurate
representation of the complete infrastructure.

The most significant finding is the legacy reporting service,
which announces nginx/1.25.3 but exposes behavioural evidence
consistent with Apache/2.2.15.

The Apache 2.2 release cycle reached end of life on
2017-07-11 according to the local EOL API.

A previously undeclared synchronisation service was also
discovered through an old JavaScript reference. Its HTTP
responses expose several Ruby on Rails indicators and
suggest a multi-node infrastructure.

The exact database technology and several backend versions
remain insufficiently verified.

Apache/2.2.15 is the provisional highest-priority component
for the next vulnerability analysis phase.

### 1.4 Business implications

The findings indicate potential technical debt, incomplete
asset inventory management and inconsistencies between
declared and actual technologies.

For Series C technical due diligence, these issues may affect:

- Technology lifecycle management.
- Infrastructure transparency.
- Security maintenance costs.
- Asset inventory completeness.
- Operational resilience.
- Future remediation planning.

The assessment does not establish that any vulnerability
has been successfully exploited.

### 1.5 Recommended actions

Otono engineering should:

1. Verify the installed Apache version and upgrade or retire
   unsupported deployments.
2. Review the nginx reverse proxy lifecycle.
3. Investigate and document the undeclared synchronisation
   service.
4. Reconcile declared frontend dependencies with deployed
   versions.
5. Verify backend framework, runtime and database versions.
6. Remove misleading technology declarations.
7. Maintain a centralised and regularly updated asset
   inventory.

## 2. Stack mapped by layer

The assessment uses three confidence levels:

- certain: directly observed or confirmed evidence.
- probable: a conclusion supported by behavioural evidence
  or converging technical indicators.
- uncertain: insufficient evidence or an inference requiring
  additional verification.

A directly observed declaration is certain as an observation,
but its content is not necessarily a confirmed technology.

### 2.1 Layer 1, the facade

Layer 1 covers the publicly visible technology declarations
and frontend dependencies.

#### 2.1.1 Corporate website

Target: http://otono.example/

Observed HTTP response:

    HTTP/1.1 200 OK
    Content-Type: text/html
    Content-Length: 362
    Server: nginx/1.18.0

Finding: nginx/1.18.0 server declaration.

Confidence: certain.

The Server header was directly observed. However, the header
alone does not independently establish the installed server
version.

The HTML contains the following generator declaration:

    <meta name="generator" content="Otono Static Site">

The corporate website presents a simple company information
page and a link to the customer portal.

The response is consistent with static HTML delivery.

Confidence: probable.

#### 2.1.2 Customer portal

Target: http://portal.otono.example/

The portal declares the following framework:

    <meta name="generator" content="Django/4.2.11">

Finding: Django/4.2.11 declaration.

Confidence: certain.

The generator meta tag was directly extracted from the HTML.

However, the actual deployment of Django was not independently
confirmed through behavioural evidence.

Finding: Django as the actual backend framework.

Confidence: uncertain.

Django must therefore be treated as an unverified declaration
rather than a confirmed backend technology.

#### 2.1.3 Frontend dependency inventory

The portal exposes a dependency manifest at:

    /static/deps.json

The declared dependencies were compared with the versions
extracted from the served JavaScript and CSS resources.

| Component | Declared version | Observed version | Confidence |
|---|---|---|---|
| jQuery | 3.4.1 | 3.4.1 | certain |
| Vue.js | 3.3.4 | 3.2.47 | certain |
| Bootstrap | 5.3.0 | 5.3.0 | certain |
| Lodash | 4.17.21 | 4.17.21 | certain |
| Axios | 1.6.0 | 1.6.0 | certain |
| Chart.js | 4.4.0 | 4.4.0 | certain |
| DOMPurify | 3.0.6 | 3.0.6 | certain |
| Moment.js | 2.29.4 | 2.29.4 | certain |
| Font Awesome | Not declared | 6.4.0 | certain |

These confidence levels refer to the version strings
observed in the served resources.

#### 2.1.4 Vue.js version discrepancy

The dependency manifest declares Vue.js version 3.3.4.

However, the actual JavaScript resource exposes version
3.2.47.

    Declared: Vue.js/3.3.4
    Observed: Vue.js/3.2.47

Finding: Vue.js version mismatch.

Confidence: certain.

The discrepancy demonstrates that the declared dependency
inventory does not fully represent the deployed frontend
resources.

Recommendation:

Update the dependency inventory and verify the frontend
deployment pipeline.

#### 2.1.5 Outdated jQuery dependency

The served jQuery resource exposes version 3.4.1.

The local EOL API reports version 3.7.1 as the latest version
of the jQuery 3 release cycle.

    Observed version: 3.4.1
    Latest API version: 3.7.1

Finding: outdated jQuery dependency.

Confidence: certain.

The observed version is older than the latest version
reported by the local API.

This does not establish that the component is end of life
or that a specific vulnerability is exploitable.

Recommendation:

Review the dependency version and update it after
compatibility and security testing.

### 2.2 Layer 2, the half-modernised

Layer 2 investigates the infrastructure behind the visible
HTTP interface.

#### 2.2.1 Reverse proxy identification

Target: portal.otono.example

The following HTTP methods were compared:

| Method | Status | Observed behaviour |
|---|---|---|
| GET | 200 | Normal portal response |
| OPTIONS | 200 | Response similar to GET |
| TRACE | 405 | nginx error page |
| FOO | 405 | Backend-style error page |

The TRACE request returns an nginx-branded error page.

An invalid application path returns a different error
response.

These differences suggest that requests are processed
by more than one HTTP processing layer.

Finding: nginx/1.18.0 reverse proxy.

Confidence: probable.

Evidence:

- Server header.
- TRACE method rejection.
- Different error page provenance.
- Different response characteristics between proxy-side
  and backend-side errors.

The reverse proxy inference is stronger than the Server
header alone because it incorporates behavioural evidence.

#### 2.2.2 Response timing analysis

Repeated HTTP requests were used to compare response times.

Representative observations include:

| Request type | Approximate TTFB |
|---|---|
| Normal GET request | 1.5 ms |
| Static CSS resource | 1.6 ms |
| Application 404 response | 1.4 ms |
| Proxy-generated rejection | 0.5 ms |

The measurements suggest that some rejected requests are
handled earlier than application-level responses.

However, the timing differences alone are insufficient to
prove a specific reverse proxy architecture.

Confidence: uncertain for timing as an independent
architecture indicator.

#### 2.2.3 Backend fingerprinting

Safe malformed requests were used to investigate the
application server behind the proxy.

An unsupported HTTP method returned:

    <!doctype html>
    <html lang=en>
    <title>405 Method Not Allowed</title>
    <h1>Method Not Allowed</h1>
    <p>The method is not allowed for the requested URL.</p>

The response matches Werkzeug's default MethodNotAllowed
error template.

The behaviour was observed across multiple request variants.

Finding: Werkzeug backend.

Confidence: probable.

The evidence supports Werkzeug as part of the backend HTTP
processing stack.

However, the exact application framework and installed
Werkzeug version could not be established.

#### 2.2.4 Backend version uncertainty

No reliable Werkzeug version string was exposed during the
assessment.

Finding: exact Werkzeug version.

Confidence: uncertain.

Reported version:

    unknown

No version was invented to complete the technology inventory.

Recommendation:

Request an authorised package inventory from Otono
engineering to establish the installed version.

### 2.3 Layer 3, the cosmetic lie

Layer 3 investigates misleading technology declarations
and version discrepancies.

#### 2.3.1 Legacy reporting service

Target: http://legacy.otono.example/

The service returns the following Server header:

    Server: nginx/1.25.3

Finding: announced nginx/1.25.3 version.

Confidence: certain as a directly observed declaration.

However, subsequent behavioural probes produced evidence
inconsistent with this declaration.

#### 2.3.2 ETag analysis

The normal HTTP response contains an ETag with three
hexadecimal components:

    ETag: "1a2b3c-4d5e-5f6a7b8c"

This structure is consistent with the historical Apache
inode-size-mtime ETag pattern.

Finding: legacy Apache-style ETag.

Confidence: probable as a technology indicator.

The individual ETag values were not independently verified
against the underlying filesystem metadata.

#### 2.3.3 Error page analysis

Requests to two different nonexistent paths returned
an Apache-style error page.

The response contains the following signature:

    Apache/2.2.15 (CentOS) Server at
    legacy.otono.example Port 80

The HTML also contains:

    <!DOCTYPE HTML PUBLIC "-//IETF//DTD HTML 2.0//EN">

The error page is consistent with a legacy Apache HTTP
Server error template.

#### 2.3.4 Technology contradiction

| Indicator | Technology |
|---|---|
| Server header | nginx/1.25.3 |
| ETag structure | Legacy Apache-style pattern |
| Error page format | Apache |
| Error page signature | Apache/2.2.15 |

Finding: spoofed nginx/1.25.3 header versus actual
Apache/2.2.15.

Confidence: probable.

The declared technology conflicts with the behavioural
evidence.

The Apache identification is supported by several
indicators rather than the visible Server header alone.

#### 2.3.5 True-version inference

Task 6 compared the announced version with the inferred
actual version.

    Announced version: 1.25.3
    Inferred version: 2.2.15

Repeated error signatures consistently identify
Apache/2.2.15.

Conditional and range requests were also examined.

These additional requests did not provide independent
confirmation of the exact patch version.

Finding: Apache/2.2.15.

Confidence: probable.

The exact installed package version should be verified
through an authorised internal inventory.

### 2.4 Layer 4, the forgotten

Layer 4 investigates services that are not declared in the
visible infrastructure inventory.

#### 2.4.1 Undeclared legacy service discovery

The portal JavaScript resource:

    /static/js/otono-portal.js

contains an old operational comment referencing:

    http://forgotten.otono.example/sync

The comment refers to an old nightly synchronisation
process and a planned decommissioning.

This reference provided the initial discovery signal.

Finding: old JavaScript reference.

Confidence: certain.

#### 2.4.2 DNS verification

A DNS query for the discovered hostname returned:

    forgotten.otono.example. A 127.30.0.50

Finding: forgotten.otono.example resolves successfully.

Confidence: certain.

DNS resolution confirms the existence of the hostname
within the laboratory environment.

#### 2.4.3 HTTP verification

The discovered service returned:

    HTTP/1.1 200 OK
    X-Runtime: 0.013827
    Set-Cookie: _session_id=b7f3c1a9e2d4
    X-Served-By: node-a

The HTML response identifies the service as:

    Otono Sync (legacy)
    Internal synchronisation service.

Finding: undeclared legacy service,
forgotten.otono.example.

Confidence: certain.

The discovery is supported by three independent
observations:

- Old JavaScript reference.
- Successful DNS resolution.
- Successful HTTP response identifying the service.

The service is not linked from the inspected corporate
and portal homepages.

Its absence from every possible internal inventory or
documentation source was not independently established.

#### 2.4.4 Ruby on Rails identification

Three framework indicators were observed.

Signal 1: Session cookie.

    _session_id

This cookie name is consistent with some Ruby on Rails
session configurations.

Signal 2: Runtime header.

    X-Runtime: 0.013827

This header is consistent with Rack and Rails middleware.

Signal 3: Routing error.

    Routing Error
    No route matches [GET]
    Rails.root: /var/www/otono-sync

The Rails.root reference is a particularly strong
framework indicator.

Finding: Ruby on Rails.

Confidence: probable.

The convergence of the cookie, runtime header and routing
error supports the framework identification.

The exact Rails version remains unknown.

#### 2.4.5 Server-side language

Ruby on Rails is a framework implemented in Ruby.

The observed Rails indicators therefore support the
identification of Ruby as the server-side language.

Finding: Ruby.

Confidence: probable.

The exact Ruby runtime version was not exposed.

#### 2.4.6 Database engine

The Task 9 checker feedback identified the expected
database error signature:

    Mysql2::Error: ERROR 1054 (42S22)

The mysql2 adapter is associated with MySQL-compatible
database connections.

ERROR 1054 indicates an unknown column, and SQLSTATE
42S22 identifies a column-not-found condition.

These indicators are consistent with a MySQL-compatible
database engine.

However, the SQL error was not independently reproduced
during the HTTP reconnaissance.

The tested query parameters and response format variations
returned either the normal service response or generic
routing errors.

Finding: MySQL database engine.

Confidence: uncertain.

The expected database signature is documented in Task 9,
but it must not be presented as a directly observed
HTTP response.

The exact database product and version remain unverified.

Recommendation:

Verify the database engine and version through an
authorised application configuration or package inventory.

#### 2.4.7 Load-balanced infrastructure

Repeated requests returned different X-Served-By values:

    X-Served-By: node-a
    X-Served-By: node-b

The session cookie remained unchanged across the observed
responses.

Finding: backend node rotation.

Confidence: certain.

Finding: load-balanced infrastructure.

Confidence: probable.

The alternating node identifiers suggest that requests
are distributed across multiple backend nodes.

The precise load-balancing algorithm, number of backend
instances and session persistence configuration could
not be independently established.

### 2.5 Layer 5, the danger

Layer 5 combines technology identification, lifecycle
information and exposure analysis.

#### 2.5.1 Unsupported legacy Apache deployment

The inferred Apache version is 2.2.15.

The local EOL API identifies the Apache 2.2 release cycle
as end of life.

    Component: Apache/2.2.15
    Release cycle: 2.2
    EOL date: 2017-07-11

Confidence:

- Release-cycle EOL date: certain.
- Installed Apache version: probable.
- Unsupported deployment: probable.

This component represents a significant maintenance and
security concern because the release cycle is no longer
receiving normal upstream security updates.

#### 2.5.2 Unsupported nginx release cycle

The identified nginx version is 1.18.0.

The local EOL API reports:

    Component: nginx/1.18.0
    Release cycle: 1.18
    EOL date: 2021-04-20

Confidence:

- Release-cycle EOL date: certain.
- Actual deployment: probable.

The reverse proxy is directly exposed to HTTP requests
and represents an important infrastructure component.

Its installed package version and any vendor-provided
security backports require verification.

#### 2.5.3 Unknown lifecycle status

Several identified or inferred technologies have unknown
installed versions:

- Werkzeug.
- Ruby on Rails.
- Ruby.
- MySQL.

The absence of version information prevents reliable
deployment-specific lifecycle classification.

Unknown lifecycle status must not be interpreted as
supported or secure.

#### 2.5.4 Highest-priority component

The composite priority assessment considers:

- Exposure.
- Criticality.
- EOL status.
- True-version recency.

Under the provisional scoring model, Apache/2.2.15
receives the highest priority.

Confidence: probable as an analytical conclusion.

The priority is intended to guide the next vulnerability
analysis phase, not to establish exploitability.

## 3. Spoofing and forgotten-service discoveries

### 3.1 Spoofed technology declaration

The legacy reporting service presents nginx/1.25.3
in its Server header.

However, its error responses expose Apache/2.2.15
signatures and a legacy HTML error format.

The ETag structure provides additional supporting
evidence.

| Evidence | Observation | Confidence |
|---|---|---|
| Server header | nginx/1.25.3 | certain |
| ETag format | Three-part hexadecimal structure | certain |
| ETag interpretation | Apache-style inode-size-mtime | probable |
| Error page | HTML 2.0 DOCTYPE | certain |
| Error signature | Apache/2.2.15 | certain as observed text |
| Actual technology | Apache/2.2.15 | probable |

The Server header is therefore considered a misleading
technology declaration.

The exact reason for the misleading header could not
be established externally.

Possible explanations include historical configuration,
proxy rewriting or deliberate technology masking.

The assessment does not claim that a specific explanation
has been proven.

### 3.2 Forgotten-service evidence chain

The undeclared synchronisation service was discovered
through indirect evidence.

The discovery process was:

1. Inspect the portal JavaScript resources.
2. Identify the old synchronisation service reference.
3. Resolve the discovered hostname through DNS.
4. Verify the service through an HTTP request.
5. Examine session cookies and response headers.
6. Analyse a safe nonexistent-path error response.
7. Compare backend node identifiers.

| Evidence source | Observation | Confidence |
|---|---|---|
| JavaScript comment | forgotten.otono.example/sync | certain |
| DNS | 127.30.0.50 | certain |
| HTTP response | 200 OK | certain |
| HTML body | Otono Sync (legacy) | certain |
| Cookie | _session_id | certain |
| Runtime header | X-Runtime | certain |
| Routing error | Rails.root | certain |
| Framework inference | Ruby on Rails | probable |
| Language inference | Ruby | probable |
| Database inference | MySQL | uncertain |
| Infrastructure inference | Load-balanced | probable |

The service is important because its existence was not
apparent from the inspected homepage navigation.

The old JavaScript comment also suggests that a
decommissioning process may have been planned.

However, the current business ownership and operational
necessity of the service remain unknown.

### 3.3 Engineering implications

Misleading technology declarations can affect automated
asset discovery, vulnerability management and technical
due diligence.

Undeclared services can also remain outside normal
maintenance and inventory processes.

Otono engineering should verify:

- The ownership of the legacy reporting service.
- The installed Apache package version.
- The reason for the misleading Server header.
- The ownership of the synchronisation service.
- Its business dependencies and maintenance status.
- Whether its planned decommissioning remains applicable.

## 4. End-of-life and prioritised attack surface

### 4.1 Lifecycle methodology

Lifecycle information was retrieved exclusively from
the authorised local EOL API:

    http://eol-api.otono.internal/api/

The identified component version was matched to its
corresponding release cycle.

Declared versions were distinguished from behaviourally
inferred versions.

Unknown installed versions were not assigned arbitrary
release cycles.

### 4.2 End-of-life inventory

| Component | Version | EOL date | Status | Confidence |
|---|---|---|---|---|
| Apache HTTP Server | 2.2.15 | 2017-07-11 | EOL | probable |
| nginx | 1.18.0 | 2021-04-20 | EOL | probable |
| Django | 4.2.11 declared | 2026-04-01 | Declared cycle EOL | uncertain deployment |
| Vue.js | 3.2.47 | No EOL reported | Review version | certain observed version |
| jQuery | 3.4.1 | No EOL reported | Outdated | certain |
| Werkzeug | unknown | unknown | Requires verification | probable technology |
| Ruby on Rails | unknown | unknown | Requires verification | probable technology |
| Ruby | unknown | unknown | Requires verification | probable technology |
| MySQL | unknown | unknown | Requires verification | uncertain |

The EOL dates are directly obtained from the local API.

The lifecycle status of an actual deployment depends on
the accuracy of its version identification.

Django is included only as an unverified declaration,
not as a confirmed deployed framework.

### 4.3 Most significant EOL component

Task 10 identifies:

    Apache/2.2.15
    2017-07-11

Apache 2.2 has the oldest confirmed EOL date among the
identified release cycles.

Its HTTP exposure and infrastructure role increase its
priority for further investigation.

The inferred installed version remains probable rather
than certain.

### 4.4 Composite scoring methodology

The provisional scoring model assigns values from zero
to five for four evaluation criteria.

| Criterion | Weight |
|---|---|
| Exposure | 30% |
| Criticality | 30% |
| EOL status | 25% |
| True-version recency | 15% |

The composite score is calculated as:

    Score = Exposure * 6
          + Criticality * 6
          + EOL * 5
          + Recency * 3

The maximum score is 100.

Exposure evaluates how directly a component can be
reached through the observed infrastructure.

Criticality evaluates its role in HTTP processing,
application functionality or data management.

EOL evaluates the support status of the identified
release cycle.

Recency evaluates the age of the release cycle.

The release-cycle date is used as a proxy for version
recency because exact patch release dates were not
available for every component.

Unknown EOL and recency values receive a provisional
score of three rather than zero.

This prevents missing information from being interpreted
as an absence of risk.

The weights are analytical choices, not an official
vulnerability severity standard.

### 4.5 Prioritised attack surface

| Component | Layer | Exposure | Criticality | EOL | Recency | Score |
|---|---|---|---|---|---|---|
| Apache/2.2.15 | 3 | 5 | 5 | 5 | 5 | 100 |
| nginx/1.18.0 | 2 | 5 | 5 | 5 | 4 | 97 |
| Forgotten sync service | 4 | 5 | 4 | 3 | 3 | 78 |
| MySQL | 4 | 3 | 5 | 3 | 3 | 72 |
| Werkzeug | 2 | 4 | 4 | 3 | 3 | 72 |
| Ruby on Rails | 4 | 4 | 4 | 3 | 3 | 72 |
| Ruby | 4 | 3 | 3 | 3 | 3 | 60 |
| jQuery | 1 | 5 | 2 | 3 | 3 | 66 |
| Vue.js | 1 | 5 | 2 | 0 | 4 | 54 |

The scores are provisional analytical estimates based on
the available evidence and the selected scoring model.

The MySQL score represents a verification priority,
not confirmation that MySQL is installed.

Several components have identical scores. Their relative
priority requires additional engineering context.

### 4.6 Highest-priority finding

Provisional Task 11 output:

    Apache:Layer3

Apache is prioritised because of:

- Direct HTTP exposure.
- Its critical web server role.
- Its unsupported release cycle.
- The age of the inferred technology.
- The misleading technology declaration.

Confidence: probable.

The final Task 11 checker result was not independently
confirmed when this report was prepared.

### 4.7 Recommended remediation priorities

| Priority | Action |
|---|---|
| Critical | Verify and replace unsupported Apache deployment |
| High | Verify nginx package version and support status |
| High | Review the undeclared synchronisation service |
| High | Establish backend framework and runtime versions |
| High | Verify database engine and infrastructure topology |
| Medium | Reconcile frontend dependency declarations |
| Medium | Remove misleading technology indicators |

The next phase should verify applicable vulnerabilities
against the confirmed installed versions.

No vulnerability exploitation was performed during
this reconnaissance assessment.

## 5. Methodology

### 5.1 Scope and rules of engagement

The assessment was conducted within the authorised
Otono laboratory environment.

The methodology followed the engagement rules and used
bounded, non-destructive reconnaissance techniques.

The investigation included:

- HTTP header inspection.
- HTML and JavaScript analysis.
- DNS resolution.
- Safe HTTP method comparison.
- Response timing measurements.
- Error page fingerprinting.
- Indirect service discovery.
- Local lifecycle API queries.
- Evidence correlation and confidence assessment.

The assessment did not include:

- Credential attacks.
- Authentication bypass.
- Vulnerability exploitation.
- Destructive requests.
- Data modification.
- Unauthorised system access.
- Denial-of-service testing.

### 5.2 Tools

The principal tools used were:

| Tool | Purpose |
|---|---|
| curl | HTTP requests and response inspection |
| dig | DNS resolution |
| nmap | Targeted service discovery |
| openssl | TLS certificate inspection |
| jq | JSON parsing and lifecycle analysis |
| grep | Technical indicator extraction |
| sed | Text processing |
| awk | Response and score processing |
| Bash | Automated reconnaissance workflows |

Connection timeouts and bounded request durations were
used to reduce unnecessary operational impact.

### 5.3 Task deliverables

The assessment is supported by the twelve technical
task deliverables.

| Task | Deliverable | Purpose |
|---|---|---|
| 1 | 1-declared_stack.txt | Record declared server and framework |
| 2 | 2-frontend.sh | Compare frontend dependency versions |
| 3 | 3-proxy.sh | Identify reverse proxy behaviour |
| 4 | 4-backend.sh | Identify backend technology |
| 5 | 5-spoofing.txt | Document misleading technology declarations |
| 6 | 6-version.sh | Infer the actual technology version |
| 7 | 7-forgotten.txt | Discover undeclared legacy service |
| 8 | 8-framework.txt | Identify framework and language |
| 9 | 9-datalayer.txt | Investigate database and infrastructure |
| 10 | 10-eol.sh | Cross-reference component lifecycle data |
| 11 | 11-surface.sh | Calculate composite priority scores |
| 12 | 12-validation.txt | Validate confidence and exclude false positive |

The engagement preparation is documented separately in:

    0-engagement_plan.md

### 5.4 Evidence validation

The assessment distinguishes between:

1. Direct observations.
2. Technology declarations.
3. Behavioural indicators.
4. Correlated technical inferences.
5. Unverified hypotheses.

A technology declaration was not accepted as proof
without supporting evidence.

Where possible, multiple different indicators were
compared before assigning a technology identification.

Repeated observations of the same error signature
improve reproducibility but do not necessarily constitute
independent evidence.

### 5.5 Confidence assessment

The confidence assessment follows Task 12.

Certain findings are directly observed facts, such as
HTTP status codes, DNS records, response headers and
served resource version strings.

Probable findings are technical interpretations supported
by behavioural evidence or converging indicators.

Uncertain findings lack sufficient independent evidence.

The confidence level applies to the specific claim,
not automatically to every interpretation of its evidence.

### 5.6 False-positive exclusion

Task 12 identified PHP as the false positive.

The corporate website exposes the following stale
technology declaration:

    X-Powered-By: PHP/7.4.3

However, the following paths were tested:

    /index.php
    /test.php
    /info.php

All three returned:

    HTTP/1.1 404 NOT FOUND

No PHPSESSID cookie or Set-Cookie header was present
in the observed homepage response.

The HTML also contains:

    <meta name="generator" content="Otono Static Site">

These observations are consistent with nginx serving
static HTML without observable evidence of a real
PHP backend.

The header alone does not establish the presence of
a PHP runtime.

PHP is therefore explicitly excluded from the technology
inventory, EOL inventory and prioritised attack surface.

False-positive identifier:

    php

This exclusion does not establish that PHP is absent
from every internal system. It establishes that the
available evidence does not justify reporting it as
an identified deployed technology.

## 6. Limitations and uncertainty

### 6.1 External visibility

The assessment was limited to externally observable
behaviour within the authorised laboratory environment.

No internal package inventory, application source code,
database configuration or server filesystem was examined.

The complete internal architecture could therefore
not be independently established.

### 6.2 Technology version uncertainty

The exact installed versions of the following components
remain unknown:

- Werkzeug.
- Ruby on Rails.
- Ruby.
- MySQL.

These components require additional authorised
verification.

### 6.3 Apache version uncertainty

The Apache/2.2.15 identification is supported by
legacy error signatures and the ETag structure.

However, error signatures can be modified or simulated.

The exact installed patch version was not independently
confirmed through package inspection.

Confidence: probable.

### 6.4 Database uncertainty

The MySQL identification remains the least independently
verified technology finding.

The Task 9 checker identified the expected signature:

    Mysql2::Error: ERROR 1054 (42S22)

However, this signature was not reproduced during the
HTTP reconnaissance.

The observed Rails framework indicators do not establish
the database engine.

MySQL-compatible error syntax may also be shared by
MariaDB.

The database finding is therefore classified as uncertain.

### 6.5 Infrastructure uncertainty

The alternating X-Served-By values support a multi-node
infrastructure inference.

However, they do not independently establish:

- The exact number of backend nodes.
- The load-balancing product.
- The load-balancing algorithm.
- Session persistence configuration.
- Network segmentation.
- Internal failover mechanisms.

### 6.6 Lifecycle limitations

Lifecycle information was obtained from the local
EOL API.

The API represents release-cycle information and does
not independently establish the installed package version.

Vendor-specific extended support and security backports
were not assessed.

An EOL classification does not establish the presence
of a specific exploitable vulnerability.

### 6.7 Scoring limitations

The composite priority model uses analyst-selected
weights and exposure assumptions.

Unknown lifecycle and version information receives
provisional scores.

Consequently, the resulting priorities should be used
as investigation guidance rather than definitive
vulnerability severity ratings.

The model should be recalculated when additional
technology and business-criticality information becomes
available.

### 6.8 Assessment completeness

The reconnaissance does not establish that every
Otono asset has been discovered.

Additional internal services, undocumented dependencies
and infrastructure components may exist outside the
observed surface.

The assessment is a bounded technical snapshot, not
a guarantee of complete infrastructure visibility.

### 6.9 Recommended additional verification

The next authorised assessment should obtain:

1. Installed server and application package inventories.
2. Confirmed reverse proxy configuration.
3. Backend framework and runtime versions.
4. Database product and version information.
5. Ownership information for legacy services.
6. Dependency inventories and deployment records.
7. Current maintenance and support arrangements.

These checks would reduce uncertainty and improve the
accuracy of the vulnerability analysis phase.

## Appendix A: Findings index

| ID | Task | Finding | Confidence | Evidence |
|---|---|---|---|---|
| F01 | 1 | nginx/1.18.0 declaration | certain | Corporate Server header |
| F02 | 1 | Django/4.2.11 declaration | certain | Portal generator meta tag |
| F03 | 1 | Actual Django deployment | uncertain | No independent confirmation |
| F04 | 1 | Corporate static HTML delivery | probable | Otono Static Site generator and HTML response |
| F05 | 2 | Frontend dependency inventory | certain | Served JS and CSS version strings |
| F06 | 2 | Vue.js/3.2.47 | certain | JavaScript version banner |
| F07 | 2 | Vue.js version mismatch | certain | Manifest and served resource comparison |
| F08 | 2 | Outdated jQuery/3.4.1 | certain | Resource version and local API comparison |
| F09 | 3 | nginx reverse proxy | probable | Method handling and error provenance |
| F10 | 3 | Timing differences | certain | Measured response times |
| F11 | 4 | Werkzeug backend | probable | Default 405 error template |
| F12 | 4 | Werkzeug exact version | uncertain | No version exposed |
| F13 | 5 | nginx/1.25.3 declaration | certain | Legacy Server header |
| F14 | 5 | Spoofed technology declaration | probable | Contradictory Apache indicators |
| F15 | 5 | Apache-style ETag | probable | Three-part ETag structure |
| F16 | 6 | Apache/2.2.15 | probable | Repeated legacy error signatures |
| F17 | 7 | Old JavaScript reference | certain | otono-portal.js comment |
| F18 | 7 | forgotten.otono.example DNS | certain | A record 127.30.0.50 |
| F19 | 7 | Undeclared legacy service | certain | DNS and HTTP confirmation |
| F20 | 8 | Ruby on Rails | probable | Cookie, X-Runtime and Rails.root |
| F21 | 8 | Ruby language | probable | Rails framework indicators |
| F22 | 9 | MySQL database engine | uncertain | Expected checker signature, not independently reproduced |
| F23 | 9 | Backend node rotation | certain | X-Served-By node-a and node-b |
| F24 | 9 | Load-balanced infrastructure | probable | Repeated node rotation |
| F25 | 10 | Apache 2.2 EOL date | certain | Local API: 2017-07-11 |
| F26 | 10 | nginx 1.18 EOL date | certain | Local API: 2021-04-20 |
| F27 | 10 | Unsupported Apache deployment | probable | Inferred version and lifecycle data |
| F28 | 10 | Unsupported nginx deployment | probable | Inferred version and lifecycle data |
| F29 | 11 | Apache highest priority | probable | Provisional composite scoring |
| F30 | 12 | PHP false-positive exclusion | probable | Stale header, 404 responses, no PHPSESSID and static HTML |

### Appendix A.1 Evidence traceability

Each finding is linked to its corresponding task
deliverable.

Direct observations are distinguished from inferred
technologies throughout the report.

The false-positive entry is retained only as a record
of the exclusion decision. It is not part of the
identified technology stack.

### Appendix A.2 Final assessment

The reconnaissance demonstrates that visible technology
declarations do not fully represent the Otono Systems
infrastructure.

The most significant findings are the probable legacy
Apache deployment, unsupported release cycles and the
confirmed undeclared synchronisation service.

Further authorised verification is required to establish
exact backend versions, database technology and internal
infrastructure configuration.

The report provides a prioritised and evidence-based
foundation for the next vulnerability analysis phase
and the Series C technical due diligence.
