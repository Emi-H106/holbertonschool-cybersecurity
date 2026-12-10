#!/bin/bash

TARGET="files.carmichael.lab"

# Consume the credential recovered in Task 9 (user:password form) rather
# than hard-coding it, so this script spends the actual recovered secret
CRED_FILE="${1:-results/9_ldap_description_hunt.txt}"

if [[ -f "${CRED_FILE}" ]]; then
    CRED_LINE=$(head -n1 "${CRED_FILE}")
else
    CRED_LINE=$(./9-ldap_description_hunt.sh)
fi

USER="${CRED_LINE%%:*}"
PASS="${CRED_LINE#*:}"

# Authenticate with the recovered credential and re-enumerate shares
# that the anonymous session of Task 3 could not read
RESULT=$(smbmap -H "${TARGET}" -u "${USER}" -p "${PASS}" 2>/dev/null \
    | awk '/READ ONLY|READ, WRITE/ {print $1}' \
    | grep -ivE '^(public|backups|IPC\$|ADMIN\$|C\$)$' \
    | head -n1)

if [[ -n "${RESULT}" ]]; then
    echo "${RESULT}: READ granted as ${USER}"
fi
