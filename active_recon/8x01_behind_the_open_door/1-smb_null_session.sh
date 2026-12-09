#!/bin/bash

TARGET="files.carmichael.lab"

SHARE=$(smbclient -L "//${TARGET}" -N 2>/dev/null \
    | awk '/Disk/ {print $1}' \
    | grep -vE '^(ADMIN\$|C\$|IPC\$|print\$)$' \
    | grep -iE '^public$')

DOMAIN=$(rpcclient -U "" -N "${TARGET}" -c "lsaquery" 2>/dev/null \
    | grep -i "Domain Name" \
    | awk -F': ' '{print $2}' \
    | tr -d '[:space:]')

echo "${SHARE}"
echo "${DOMAIN}"
