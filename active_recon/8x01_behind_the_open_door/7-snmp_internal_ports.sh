#!/bin/bash

TARGET="monitor.carmichael.lab"
COMMUNITY="private"

# Query the host's internal view of listening ports and service OIDs
# via tcpConnTable (OID 1.3.6.1.2.1.6.13.1.1) -- only externally-bound
# listening-port data is visible here
TCP_CONN_TABLE=$(snmpwalk -v2c -c "${COMMUNITY}" "${TARGET}" \
    1.3.6.1.2.1.6.13.1.1 2>/dev/null)

# The internal/loopback-only service is leaked via the NET-SNMP-EXTEND-MIB
# extend output, which republishes raw listening-port and service data
EXTEND_OUTPUT=$(snmpwalk -v2c -c "${COMMUNITY}" "${TARGET}" \
    1.3.6.1.4.1.8072.1.3 2>/dev/null)

# Known externally-reachable listening ports (seen on the standard
# tcpConnTable / an external scan) -- used to tell the externally
# masked service apart from everything else that is also listening
EXTERNAL_PORTS="22 199 445 3000 3001 8080 389"

# Correlate each listening-port line's service name with its port number
LISTEN_LINE=$(printf '%s\n%s\n' "${TCP_CONN_TABLE}" "${EXTEND_OUTPUT}" \
    | grep "LISTEN" \
    | grep "127\.0\.0\.1:" \
    | head -n 1)

PORT=$(echo "${LISTEN_LINE}" | sed -E 's/.*127\.0\.0\.1:([0-9]+).*/\1/')
SERVICE=$(echo "${LISTEN_LINE}" | sed -E 's/.*LISTEN[[:space:]]+([a-zA-Z0-9_-]+).*/\1/')

# Select the service/port only if it is not among the externally
# visible ports, i.e. it is the one the external scan never saw
if [[ -n "${PORT}" ]] && ! grep -qw "${PORT}" <<< "${EXTERNAL_PORTS}"; then
    echo "${SERVICE}/${PORT}"
fi
