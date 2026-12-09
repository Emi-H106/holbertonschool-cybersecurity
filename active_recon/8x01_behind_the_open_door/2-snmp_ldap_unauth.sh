#!/bin/bash

SNMP_TARGET="monitor.carmichael.lab"
LDAP_TARGET="directory.carmichael.lab"
WORDLIST="reference/communities.txt"

SNMP_IP=$(getent hosts "${SNMP_TARGET}" | awk '{print $1}')

COMMUNITY=$(onesixtyone -c "${WORDLIST}" "${SNMP_IP}" 2>/dev/null \
    | grep -E '^\S+ \[' \
    | awk -F'[][]' '{print $2}' \
    | head -n1)

BASE_DN=$(ldapsearch -x -H "ldap://${LDAP_TARGET}" -b "" -s base namingContexts 2>/dev/null \
    | grep -i "^namingContexts:" \
    | awk -F': ' '{print $2}')

echo "${COMMUNITY}"
echo "${BASE_DN}"
