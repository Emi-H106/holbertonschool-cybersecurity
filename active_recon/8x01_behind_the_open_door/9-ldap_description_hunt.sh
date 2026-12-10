#!/bin/bash

TARGET="${1:-${LDAP_TARGET:-directory.carmichael.lab}}"
BASE_DN="dc=carmichael,dc=local"

RESULT=$(ldapsearch -x -H "ldap://${TARGET}" \
    -b "${BASE_DN}" \
    "(objectClass=inetOrgPerson)" description 2>/dev/null \
    | grep "^description:" \
    | sed 's/^description: //' \
    | grep -E '^[a-zA-Z0-9_.-]+:[^ ]+$' \
    | head -n1)

echo "${RESULT}"
