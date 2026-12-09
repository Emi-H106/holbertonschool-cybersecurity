#!/bin/bash

TARGET="files.carmichael.lab"

SHARE=$(smbmap -H "${TARGET}" -u "" -p "" 2>/dev/null \
    | awk '/READ ONLY|READ, WRITE/ {print $1}' \
    | grep -ivE '^(public|IPC\$)$' \
    | head -n1)

echo "${SHARE}"
