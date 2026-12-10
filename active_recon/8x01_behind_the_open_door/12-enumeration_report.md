cat > 12-enumeration_report.md << 'EOF'
# Enumeration Report, Carmichael & West LLP
For: Ridgeline engagement team

## 1. Executive summary

An unauthenticated attacker reachable on the internal network can, without
any credentials, enumerate Carmichael & West's file server, network
monitoring host and directory service, and from there recover a working
service-account credential that grants read access to the firm's client
matter files.

In concrete terms: a stranger on the network can see what shares exist on
the file server, read a legacy backup script left on one of them, use a
secret in that script to read the full process list and listening ports of
the monitoring host, and use a second secret found there — plus a third
copy of the same account's password left in a directory record nobody
audits — to authenticate as a backup service account. That account, in
turn, opens the two shares that matter most to this firm's business:
client matter files and legal templates, neither of which an anonymous
session could read. No exploitation beyond using disclosed information was
required.

## 2. Per-protocol findings

### SMB (files.carmichael.lab, 445/tcp)

- An anonymous (null) session is accepted and discloses the share list,
  domain name (`CARMICHAEL`), and share comments.
- Five shares exist: `public`, `clientmatters`, `backups`,
  `legal-templates`, and the default `IPC$`. `public` is the only share
  whose name does not follow the firm's business-unit naming convention.
- Share permissions do not match share sensitivity: the anonymous session
  has `NO ACCESS` to `clientmatters` and `legal-templates` (as expected)
  but `READ ONLY` on `backups` — a share whose contents are generally more
  sensitive (configuration, scripts, credentials) than its name suggests.
- `enumdomusers` is refused on the null session, as expected, but the
  domain's user list is fully reconstructable via RID cycling: 17 RIDs
  (1000–1016) resolve to real accounts, including a suspicious legacy
  account (`administrator_old`, RID 1015) and the service account
  `svc_backup` (RID 1016). The domain password policy (`min_password_length:
  8`) is also disclosed to the null session via `getdompwinfo`.

### SNMP (monitor.carmichael.lab, 161/udp)

- The default community `public` is disabled, but `private` is accepted
  (recovered via wordlist brute force against `reference/communities.txt`).
- The standard process table (`hrSWRunParameters`) discloses no secrets,
  but the `NET-SNMP-EXTEND-MIB` subtree republishes the output of two
  locally-configured scripts that are not otherwise protected:
  - a process listing that includes the full command line of a
    `backup-agent` process: `--account svc_backup --password Pr0d!Backup#9`
  - a raw `ss`/`netstat`-style socket listing showing `postgresql`
    listening on `127.0.0.1:5432`. Because it is loopback-only, this
    service is invisible to the standard `tcpConnTable` and to any
    external port scan, yet SNMP's internal view discloses it anyway.

### LDAP (directory.carmichael.lab, 389/tcp)

- An anonymous bind is accepted and discloses the directory's naming
  context (`dc=carmichael,dc=local`).
- The directory holds 214 user objects (`inetOrgPerson`), four groups
  (`Partners`, `Finance`, `IT-Admins`, `Administrators`), and three
  computer objects (`FILES01`, `MONITOR01`, `DC01`).
- Group naming does not reflect real authority: `Administrators` — the
  more authoritative-sounding name — has a single member,
  `svc_oldadmin`, whose `employeeType` is `disabled` and whose
  description confirms it is a decommissioned account retained for
  audit. `IT-Admins` has five members with `employeeType: active`,
  including `svc_backup`, and is the group that actually confers
  privilege today.
- The `description` attribute, a free-text field not covered by any
  access control, contains a live cleartext credential for one user:
  `svc_backup:W1nter2023!`. This is a different password from the one
  disclosed over SNMP, meaning the same account has at least two
  working passwords exposed across two unrelated protocols.

## 3. Consolidated organizational picture

Correlating the three protocols on the shared identity `svc_backup`
produces one fact none of SMB, SNMP or LDAP state on their own: this
single service account holds membership in the firm's actual privileged
group (`IT-Admins`, not the decoy `Administrators` group) and has two
distinct cleartext passwords exposed across SMB, SNMP and LDAP
(`Pr0d!Backup#9` via the SNMP extend MIB, `W1nter2023!` via the LDAP
`description` attribute). A single account compromise anywhere in this
chain is therefore not an isolated finding — it is a privileged,
cross-protocol foothold.

## 4. The enumeration chain

The leak-to-access chain, in the order it was built:

1. **SMB → SMB**: the anonymous session has unwarranted `READ ONLY`
   access to the `backups` share (Task 3).
2. **SMB → SNMP**: that share contains `backup_legacy.sh`, a deprecated
   script with `SNMP_COMMUNITY="private"` hard-coded in it (Task 5),
   handing the SMB-only reader a working SNMP community string.
3. **SNMP → credential**: walking the `NET-SNMP-EXTEND-MIB` subtree with
   that community discloses the `backup-agent` process's command line,
   including `--password Pr0d!Backup#9` for account `svc_backup`
   (Task 6).
4. **LDAP → credential (independent confirmation)**: the LDAP
   `description` attribute separately discloses `svc_backup:W1nter2023!`
   (Task 9), a second working password for the same account.
5. **Credential → authenticated access**: authenticating to SMB as
   `svc_backup` with the LDAP-sourced password flips the share-permission
   picture entirely — `public` and `backups` become `NO ACCESS`, while
   `clientmatters` and `legal-templates` become `READ ONLY` (Task 11).
   The account that looked like a low-value backup identity is in fact
   the key to the firm's most sensitive data.

## 5. Methodology

| Script | What it does | How to reproduce |
|---|---|---|
| `1-smb_null_session.sh` | Null-session SMB connect; extracts the non-default share name and domain | `smbclient -L //files.carmichael.lab -N`; domain via `rpcclient -c lsaquery` |
| `2-snmp_ldap_unauth.sh` | Brutes the SNMP community against `reference/communities.txt`; reads the LDAP naming context via anonymous bind | `onesixtyone -c reference/communities.txt <ip>`; `ldapsearch -x -b "" -s base namingContexts` |
| `3-smb_share_acl.sh` | Maps per-share permissions for the null session; isolates the unexpectedly readable share | `smbmap -H files.carmichael.lab -u "" -p ""` |
| `4-smb_rid_cycle.sh` | Resolves the domain SID and cycles RIDs via `rpcclient lookupsids` to rebuild the refused user list; pulls the password policy | `rpcclient -c lookupdomain CARMICHAEL`, then `lookupsids <SID>-<rid>` for rid in range; `rpcclient -c getdompwinfo` |
| `5-smb_share_loot.sh` | Downloads the readable share and greps its contents for secrets | `smbclient //files.carmichael.lab/backups -N -c "recurse ON; mget *"`; `grep` the files |
| `6-snmp_mib_walk.sh` | Walks the process table and the NET-SNMP-EXTEND-MIB subtree for a leaked password | `snmpwalk -v2c -c private monitor.carmichael.lab 1.3.6.1.4.1.8072.1.3` |
| `7-snmp_internal_ports.sh` | Reads the host's internal socket view via the extend MIB to find loopback-only services | `snmpwalk -v2c -c private monitor.carmichael.lab 1.3.6.1.4.1.8072.1.3`, filter for `127.0.0.1` + `LISTEN` |
| `8-ldap_dump.sh` | Dumps users, groups, OUs and computers; checks group membership against account status | `ldapsearch -x -b dc=carmichael,dc=local` for each objectClass; cross-check `employeeType` per member |
| `9-ldap_description_hunt.sh` | Scans the `description` attribute across all users for a credential-shaped value | `ldapsearch -x -b dc=carmichael,dc=local "(objectClass=inetOrgPerson)" description` |
| `10-correlate.py` | Reads the saved output of the above scripts and joins them on the shared entity `svc_backup` | `./10-correlate.py` (reads from `results/`) |
| `11-auth_pivot.sh` | Authenticates to SMB with the recovered credential and re-enumerates share permissions | `smbmap -H files.carmichael.lab -u svc_backup -p 'W1nter2023!'` |

## 6. Limitations

- **User enumeration (SMB, Task 1)**: the null session refused
  `enumdomusers` directly; this was recorded as a refusal and defeated
  indirectly via RID cycling (Task 4) rather than bypassed in place.
- **Share content (SMB, Task 3)**: `clientmatters` and `legal-templates`
  were listed but never opened during the anonymous phase — their
  `NO ACCESS` status was recorded, not tested further, until
  authenticated access was obtained in Task 11.
- **`administrator_old` (SMB, Task 4)**: this RID resolved to a real
  account with a suspicious name, outside this project's assigned scope.
  It was recorded but not investigated further; the next phase should
  determine whether it holds a working credential or elevated rights.
- **PostgreSQL (SNMP, Task 7)**: its existence and bind address were
  confirmed, but no attempt was made to reach or authenticate to it, in
  line with the Rules of Engagement (enumerate, do not exploit).
- **Second cleartext password (LDAP, Task 9)**: only the `description`
  attribute was checked for credentials; other attributes (e.g.
  `info`, custom extension attributes) were not systematically searched
  and may hold further exposed secrets.
- **Scope**: per the Rules of Engagement, no attempt was made to obtain a
  shell, escalate privileges, or access any file inside `clientmatters`
  or `legal-templates` beyond confirming read access — that is explicitly
  the next phase's work, not this one's.
