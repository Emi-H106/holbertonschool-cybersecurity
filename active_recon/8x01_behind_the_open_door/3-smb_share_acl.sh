#!/bin/bash

TARGET="files.carmichael.lab"

DEFAULT_SHARES=("IPC$" "ADMIN$" "C$" "print$")

SHARE=$(smbmap -H "${TARGET}" -u "" -p "" 2>/dev/null \
    | awk '/READ ONLY|READ, WRITE/ {print $1}' \
    | grep -ivxF -f <(printf '%s\n' "${DEFAULT_SHARES[@]}") \
    | grep -ivE '^public$' \
    | head -n1)

echo "${SHARE}"
