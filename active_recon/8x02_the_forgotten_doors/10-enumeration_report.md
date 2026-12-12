# Enumeration Report, Driftwood
For: Ridgeline web testing team
Prepared by: Ridgeline reconnaissance (active_recon/8x02_the_forgotten_doors)
Scope: Driftwood booking platform. Active enumeration only, under the
signed Rules of Engagement. Mapped and confirmed; not exploited.

## 1. Executive summary

Driftwood's public booking site hides more than it shows. Behind a
catch-all web front that answers every unknown name with the public
page sit at least three internal virtual hosts that are reachable only
by their own name, including a development/admin surface
(`admin-dev.driftwood.example`). That admin surface ships a
single-page app whose JavaScript bundles — including rarely-loaded
chunks — leak the internal API's shape and a hardcoded cloud key that
should never have reached a browser.

Following the trail end to end, we confirmed a concrete
misconfiguration: the internal endpoint `/api/v2/internal/users`
honors an undocumented `role` parameter that changes its response
without any authorization check. We stopped at confirmation. The
combination (forgotten host -> leaked route -> hidden parameter) is a
ready-made path for the testing team.

Separately, the marketing CMS (`blog.driftwood.example`) exposes a
user login and runs a plugin pinned to a version with a known
high-severity vulnerability.

## 2. Mapped surface

### Virtual hosts
Found by varying the Host header against the catch-all and classifying
by response differential (`3-vhost_finder.py`):

- `admin-dev.driftwood.example` — development/admin surface (SPA)
- `internal-api.driftwood.example` — internal API host (live)
- `blog.driftwood.example` — CMS marketing/blog site

The catch-all returns the public default (~len 2222) for any unknown
name, so these were confirmed by differential, not by status code.

### Content
Found by soft-404-aware content discovery and recursion
(`1-discovery_engine.py`, `2-recursive_discovery.py`):

- `/partner-portal/` — unlinked directory on the public site
- `/partner-portal/uploads/` — subdirectory
- `/partner-portal/uploads/config.bak` (200, len 498) — leaked
  backup file, confirmed present, contents not exfiltrated

### API endpoints and parameters
Found by JavaScript mining and API mapping
(`4-js_recon.py`, `6-api_mapper.py`, `7-param_finder.py`):

- `/api/v2/internal/status` — GET (named in JS)
- `/api/v2/internal/audit` — GET (decoy sibling)
- `/api/v2/internal/exports` — GET, POST (named in a lazy chunk)
- `/api/v2/internal/jobs` — GET, undocumented (found via structure)
- `/api/v2/internal/users` — GET; honors a hidden `role` parameter
- `/api/v2/public/search`, `/api/v2/public/status` — public GET
- Route shape `/api/v2/internal/${resource}` — templated in a chunk
- Hidden parameter: `role` on `/api/v2/internal/users`
  (no-param len 91 -> `role=1` len 671): injectable-looking and
  authorization-relevant

### Secrets
Found in a rarely-loaded JS chunk (`4-js_recon.py`):

- AWS-style access key `AKIA7DRIFTWOOD9TESTX`, hardcoded in
  `chunk.7.a7lazy.js`. Identified only; never used (RoE forbids use of
  any discovered credential or key).

### CMS
Found by CMS enumeration with version analysis (`8-cms_enum.py`) on
`blog.driftwood.example`:

- User: `editor.jdoe` (author enumeration)
- Plugin: `booking-widget 2.3.1`, pinned exactly from its readme
- Known vulnerability for that version (from the local database):
  CVE-2023-XXXX1, auth-bypass, severity high

## 3. Tooling

Each script is a standalone Python 3 tool driven by `requests`, with
bounded timeouts, a recognizable user-agent, and no hardcoded answers.
Re-run each from this directory on the lab workstation.

| Script | What it does | Re-run |
| --- | --- | --- |
| `1-discovery_engine.py` | Baselines soft-404, keeps responses that break it | `./1-discovery_engine.py http://driftwood.example` |
| `2-recursive_discovery.py` | Recurses into found dirs, infers extensions from tech | `./2-recursive_discovery.py http://driftwood.example` |
| `3-vhost_finder.py` | Fuzzes Host header, classifies real hosts by differential | `./3-vhost_finder.py driftwood.example <ip>` |
| `4-js_recon.py` | Fetches bundles and lazy chunks, extracts endpoints and keys | `./4-js_recon.py http://admin-dev.driftwood.example` |
| `5-js_triage.py` | Separates internal from external, probes liveness, flags fossils | `./5-js_triage.py http://admin-dev.driftwood.example` |
| `6-api_mapper.py` | Infers sibling routes, methods and structure | `./6-api_mapper.py http://admin-dev.driftwood.example/api/v2` |
| `7-param_finder.py` | Detects honored parameters by behavioral change | `./7-param_finder.py http://admin-dev.driftwood.example/api/v2/internal/users` |
| `8-cms_enum.py` | Enumerates users, pins plugin versions, cross-references vuln DB | `./8-cms_enum.py http://blog.driftwood.example` |
| `9-chain.py` | Walks the layers end to end and confirms the misconfiguration | `./9-chain.py` |

## 4. The chain

The isolated findings are one surface. `9-chain.py` proves it, each
step depending on the one before:

1. **Virtual host.** From the public domain, Host-header differential
   surfaces `admin-dev.driftwood.example` behind the catch-all.
2. **JavaScript.** That host's SPA bundles and lazy chunks are mined;
   they reveal internal routes and the templated shape
   `/api/v2/internal/${resource}`.
3. **API mapping.** Enumerating that shape surfaces
   `/api/v2/internal/users`, which is named nowhere in the JavaScript.
4. **Parameter.** `/api/v2/internal/users` honors a `role` parameter:
   the response changes (len 91 -> 671) with no authorization check.
5. **Confirmation.** CONFIRMED: missing authorization on `role`,
   present and not exploited.

A forgotten host name led, step by step, to a confirmed
authorization misconfiguration — invisible to a scanner that only
looks for what it was told to look for.

## 5. Methodology and limitations

**Approach.** Every tool reasons about responses instead of trusting
status codes: it baselines the not-found / catch-all behavior and
keeps only what breaks that baseline. Findings were confirmed from
HTTP evidence, and each tool is reproducible by this team.

**Confirmed.** The virtual hosts, the unlinked `config.bak`, the
internal and undocumented API routes, the honored `role` parameter,
the leaked AWS-style key, and the CMS user and vulnerable plugin
version are all present and reproducible with the tools above.

**Identified but left unexploited (for the testing team).**
- `role` on `/api/v2/internal/users`: injectable-looking and
  authorization-relevant. We confirmed the behavioral change only; we
  did not escalate, enumerate records, or pass `role=admin`.
- The AWS-style key: identified in the bundle; never used.
- `config.bak`: confirmed present; contents not retrieved.
- `booking-widget 2.3.1`: version pinned and cross-referenced to a
  known auth-bypass; the vulnerability itself was not triggered.

**What could still hide.**
- Discovery used the small lab wordlists; larger lists may reveal more
  content, hosts, parameters and API resources.
- Only GET/HEAD/OPTIONS and bounded method probes were used; routes
  that behave differently under other methods or request bodies were
  not exercised.
- JS extraction follows the webpack manifest; routes built by
  obfuscated or runtime-only logic may not appear.
- `internal-api.driftwood.example` was confirmed live but not mapped
  in depth.
- Enumeration is a point-in-time snapshot of a sprawling, fast-moving
  platform.

**Boundary.** This engagement maps and confirms. It does not exploit.
Exploitation is the next phase, from this map.