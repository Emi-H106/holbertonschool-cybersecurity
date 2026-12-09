#!/bin/bash

TARGET="monitor.carmichael.lab"
COMMUNITY="private"

# Standard tcpConnTable only shows externally-bound listeners
# The internal/loopback-only service is leaked via the NET-SNMP-EXTEND-MIB
# extend output, which republishes raw ss/netstat-style listening socket data
EXTEND_OUTPUT=$(snmpwalk -v2c -c "${COMMUNITY}" "${TARGET}" \
    1.3.6.1.4.1.8072.1.3 2>/dev/null)

RESULT=$(printf '%s\n' "${EXTEND_OUTPUT}" \
    | grep "LISTEN" \
    | grep -v "0.0.0.0\|:::" \
    | sed -E 's/.*127\.0\.0\.1:([0-9]+).*LISTEN[[:space:]]+([a-zA-Z0-9_-]+).*/\2\/\1/' \
    | head -n 1)

echo "${RESULT}"
