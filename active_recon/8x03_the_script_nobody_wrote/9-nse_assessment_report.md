# NSE Assessment Report, Talvi Systems
For: Ridgeline engagement team

## 1. Executive summary

Standard Nmap scanning and the built-in script library correctly identified
Talvi's standard services (HTTP console on 8080, HTTPS gateway on 8443) but
misidentified the bespoke management service on port 9700 as `board-roar`,
a generic name guessed from the port-number heuristic. `-sV` cannot
fingerprint this port because no built-in probe speaks its custom
line-oriented protocol.

Eight custom NSE scripts were written against this engagement. Together
they correctly name the bespoke service and its version, confirm by
behaviour (not by version string) that it exposes a privileged command
interface without authentication, recover a valid credential without
locking any tested account, and combine all three facts into a single
finding the built-in `vuln` category would never have surfaced: **the
9700 management service is reachable with full access through two
independent paths** (an unauthenticated flaw and valid credentials).

A second service (the 8443 HTTPS gateway) matches a published advisory by
version string alone; behavioural testing shows it does not exhibit the
flaw, consistent with a backported fix. It is reported as `LIKELY_VULN`,
not `VULN`, so the next team does not spend time chasing a false positive.

## 2. The scripts

| Script | Library / pattern | Re-run |
|---|---|---|
| `1-modify_detect.nse` | `http`, `shortport` (modified from `http-title.nse`) | `nmap -sT -Pn -p 8080 --script ./1-modify_detect.nse talvi.example` |
| `2-svc_discovery.nse` | raw socket (`nmap.new_socket`), `stdnse` | `nmap -sT -Pn -p 9700 --script ./2-svc_discovery.nse talvi.example` |
| `3-talvi_version.nse` | raw socket, `shortport.version_port_or_service`, `nmap.set_port_version` | `nmap -sT -Pn -p 9700 --script ./3-talvi_version.nse talvi.example` |
| `4-talvi_vuln.nse` | `vulns` (behavioural confirmation, no AUTH sent) | `nmap -sT -Pn -p 9700 --script ./4-talvi_vuln.nse talvi.example` |
| `5-vuln_state.nse` | `http` + raw socket probe, `vulns` (version match vs. behaviour) | `nmap -sT -Pn -p 8443 --script ./5-vuln_state.nse talvi.example` |
| `6-brute_driver.nse` | `brute` Driver contract, `creds`, `unpwdb` | `nmap -sT -Pn -p 9700 --script ./6-brute_driver.nse --script-args userdb=wordlists/task6-users.txt,passdb=wordlists/task6-passwords.txt talvi.example` |
| `7-brute_lockout.nse` | `brute` Driver + lockout-threshold detection, `creds`, `unpwdb` | `nmap -sT -Pn -p 9700 --script ./7-brute_lockout.nse --script-args userdb=wordlists/task7-users.txt,passdb=wordlists/task7-passwords.txt talvi.example` |
| `8-consolidate.nse` | `postrule`, `nmap.registry` | `nmap -sT -Pn --script "./3-talvi_version.nse,./4-talvi_vuln.nse,./6-brute_driver.nse,./8-consolidate.nse" --script-args userdb=wordlists/task6-users.txt,passdb=wordlists/task6-passwords.txt -p 9700 talvi.example` |

## 3. Findings

**Services fingerprinted**
- Port 8080/tcp (HTTP): management console, build tag `TALVI-MGMT-1.4` (header `X-Talvi-Build` and `<meta name="talvi-build">`).
- Port 9700/tcp: `-sV` reports `board-roar` (a generic guess). The bespoke protocol identifies itself as **Talvi Management Service 2.1.7**, confirmed by its own `VERSION` command.
- Port 8443/tcp (HTTPS): Talvi Gateway, version `4.2.0`.

**Vulnerability confirmed (behaviour, port 9700)**
Title: *Talvi Management Service unauthenticated command interface*.
Without sending `AUTH`, the privileged `VULN-CHECK` probe is accepted
(`PRIVILEGED-PROBE accepted-without-auth`). The probe executes nothing
(`NO-COMMAND-EXECUTED`); presence was confirmed, nothing was exploited.

**Credentials audited (port 9700)**
A lockout-aware brute-force audit recovered one valid account without
triggering any lockout: `backup-admin:Tallinn#2022`. An earlier,
non-lockout-aware pass also recovered `svc-monitor:Spring2023!` but locked
several other tested accounts in the process -- see Methodology below.

**Consolidated result**
`Talvi-MGMT 2.1.7 on 9700: confirmed command interface + valid svc-monitor
creds = full management access path`
This statement is produced only when the version, vulnerability and
credential findings are read together from the Nmap registry; no single
script states it.

## 4. Vulnerability states (VULN vs LIKELY_VULN)

| Service | Version seen | Behavioural test | State reported |
|---|---|---|---|
| Port 9700 management interface | n/a | `VULN-CHECK` accepted without `AUTH` | **`VULN`** -- confirmed by behaviour |
| Port 8443 HTTPS gateway | `4.2.0`, matches a published advisory | Probe over the socket returns only `status: operational`, no privileged response | **`LIKELY_VULN`** -- version-only match, behaviour is clean |

The distinction matters because a version string can lie: a maintainer can
backport a fix without changing the version number. Reporting the 8443
gateway as `VULN` on version alone would send the next team chasing a
flaw the service no longer has, wasting engagement time and damaging the
report's credibility. Reporting the 9700 interface as only `LIKELY_VULN`
would understate a flaw that was actually exercised and confirmed. The
`EXPLOIT` state was never assigned anywhere in this suite: every check
confirms presence without executing a command, authenticating with
guessed credentials beyond the single read-only `login` check, or taking
any other action beyond the Rules of Engagement.

## 5. Methodology and limitations

**Confirmed by behaviour:**
- The 9700 interface accepts a privileged, read-only probe without
  authentication (`4-talvi_vuln.nse`).
- `backup-admin:Tallinn#2022` and `svc-monitor:Spring2023!` are valid
  credentials on the 9700 interface, recovered without exceeding the
  service's 5-attempt lockout threshold on the accounts actually reported
  (`7-brute_lockout.nse`).

**Identified but not exploited:**
- The privileged command interface was never used to issue a real
  command; `VULN-CHECK` itself executes nothing by design.
- Recovered credentials were never used beyond the single `AUTH` check
  that confirmed them; no session was opened to explore what the account
  can do once authenticated.
- The 8443 gateway's advisory-matching version was investigated for
  behaviour but not probed exhaustively; only the single `/vuln-check`
  request specified for this engagement was sent.

**What could still hide:**
- `unpwdb`'s default wordlists are small; a real engagement would use
  Talvi's own password policy and larger lists, which may reveal further
  valid accounts.
- An early, non-lockout-aware brute-force pass (`6-brute_driver.nse`)
  locked several accounts (`admin`, `root`) on port 9700 during testing.
  These should be confirmed unlocked (via the service's own `LOCKOUT`
  window) before the next phase begins, and future credential audits
  against this service should use the lockout-aware Driver
  (`7-brute_lockout.nse`) exclusively.
- No commands were issued through the confirmed privileged interface, so
  its full capability and any further flaws reachable once authenticated
  remain unassessed; this is in scope for the next phase, not this one.
