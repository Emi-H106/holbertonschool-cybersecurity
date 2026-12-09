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

# User list is refused on a null session; attempted here and
# recorded on stderr only, output does not affect stdout.
rpcclient -U "" -N "${TARGET}" -c "enumdomusers" 1>&2 2>/dev/null
rpcclient -U "" -N "${TARGET}" -c "querydispinfo" 1>&2 2>/dev/null

echo "${SHARE}"
echo "${DOMAIN}"
