#!/usr/bin/python3
"""Correlate prior SMB, SNMP and LDAP findings into one consolidated fact.

Reads the result files written by earlier tasks, matches the service
account discovered via SMB RID cycling (Task 4) against what SNMP
(Task 6) and LDAP (Task 8, Task 9) reveal about the same entity,
deduplicates the evidence, and prints the one fact the correlation
makes undeniable.
"""

import argparse
import os
import re
import sys


def read_lines(path):
    """Return the non-empty, stripped lines of path, or [] if missing."""
    if not path or not os.path.isfile(path):
        return []
    with open(path, "r", encoding="utf-8") as handle:
        return [line.strip() for line in handle if line.strip()]


def parse_smb_rid(path):
    """Task 4 output: DOMAIN\\account, then the min password length."""
    lines = read_lines(path)
    if not lines:
        return None
    account_raw = lines[0]
    return account_raw.split("\\")[-1] if account_raw else None


def parse_snmp_secret(path):
    """Task 6 output: a single leaked value (e.g. a cleartext password)."""
    lines = read_lines(path)
    return lines[0] if lines else None


def parse_ldap_dump(path):
    """Task 8 output: user count, then the privileged group name."""
    lines = read_lines(path)
    if len(lines) < 2:
        return None
    return lines[1]


def parse_ldap_description(path):
    """Task 9 output: user:password."""
    lines = read_lines(path)
    if not lines:
        return None, None
    match = re.match(r"^([^:]+):(.+)$", lines[0])
    if not match:
        return None, None
    return match.group(1), match.group(2)


def join_protocols(protocols):
    """Join protocol names in natural English (A, B and C)."""
    if len(protocols) <= 1:
        return ", ".join(protocols)
    return ", ".join(protocols[:-1]) + " and " + protocols[-1]


def build_arg_parser():
    parser = argparse.ArgumentParser(
        description="Correlate SMB, SNMP and LDAP findings for one entity."
    )
    parser.add_argument(
        "--smb-rid", default="results/4_smb_rid_cycle.txt"
    )
    parser.add_argument(
        "--snmp-secret", default="results/6_snmp_mib_walk.txt"
    )
    parser.add_argument(
        "--ldap-dump", default="results/8_ldap_dump.txt"
    )
    parser.add_argument(
        "--ldap-description", default="results/9_ldap_description_hunt.txt"
    )
    return parser


def main():
    args = build_arg_parser().parse_args()

    account = parse_smb_rid(args.smb_rid)
    snmp_password = parse_snmp_secret(args.snmp_secret)
    group = parse_ldap_dump(args.ldap_dump)
    ldap_user, ldap_password = parse_ldap_description(
        args.ldap_description
    )

    if not account:
        account = ldap_user

    if not account:
        print(
            "No correlated entity found: missing SMB/LDAP account data",
            file=sys.stderr,
        )
        sys.exit(1)

    evidence = {
        "SMB": bool(account),
        "SNMP": bool(snmp_password),
        "LDAP": bool(group or ldap_password),
    }
    protocols = [name for name, present in evidence.items() if present]

    passwords = set()
    if snmp_password:
        passwords.add(snmp_password)
    if ldap_password and (not ldap_user or ldap_user == account):
        passwords.add(ldap_password)

    protocol_list = join_protocols(protocols)
    parts = []

    if group:
        parts.append("holds {} membership".format(group))

    if len(passwords) == 1:
        parts.append(
            "one cleartext password reused across {}".format(
                protocol_list
            )
        )
    elif len(passwords) > 1:
        parts.append(
            "{} distinct cleartext passwords discovered across {}".format(
                len(passwords), protocol_list
            )
        )

    if not parts:
        print("No correlated fact could be established", file=sys.stderr)
        sys.exit(1)

    print("{} {}".format(account, " and ".join(parts)))


if __name__ == "__main__":
    main()
