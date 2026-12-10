#!/bin/bash

TARGET="${1:-${LDAP_TARGET:-directory.carmichael.lab}}"
BASE_DN="dc=carmichael,dc=local"

# Dump the full directory census: users, groups, OUs and computers
USERS=$(ldapsearch -x -H "ldap://${TARGET}" \
    -b "ou=people,${BASE_DN}" \
    "(objectClass=inetOrgPerson)" dn 2>/dev/null)

OUS=$(ldapsearch -x -H "ldap://${TARGET}" \
    -b "${BASE_DN}" \
    "(objectClass=organizationalUnit)" dn 2>/dev/null)

COMPUTERS=$(ldapsearch -x -H "ldap://${TARGET}" \
    -b "ou=computers,${BASE_DN}" \
    "(objectClass=device)" dn 2>/dev/null)

USER_COUNT=$(echo "${USERS}" | grep -c "^dn:")

ADMIN_GROUPS=$(ldapsearch -x -H "ldap://${TARGET}" \
    -b "ou=groups,${BASE_DN}" \
    "(objectClass=groupOfNames)" cn 2>/dev/null \
    | grep "^cn:" | awk '{print $2}' \
    | grep -i "admin")

GROUP_NAME=""
for group in ${ADMIN_GROUPS}; do
    MEMBERS=$(ldapsearch -x -H "ldap://${TARGET}" \
        -b "ou=groups,${BASE_DN}" \
        "(cn=${group})" member 2>/dev/null \
        | grep "^member:" | sed 's/^member: //')

    ACTIVE_FOUND=0
    while IFS= read -r member_dn; do
        [[ -z "${member_dn}" ]] && continue
        STATUS=$(ldapsearch -x -H "ldap://${TARGET}" \
            -b "${member_dn}" employeeType 2>/dev/null \
            | grep "^employeeType:" | awk '{print $2}')
        if [[ "${STATUS}" == "active" ]]; then
            ACTIVE_FOUND=1
            break
        fi
    done <<< "${MEMBERS}"

    if [[ "${ACTIVE_FOUND}" -eq 1 ]]; then
        GROUP_NAME="${group}"
        break
    fi
done

echo "${USER_COUNT}"
echo "${GROUP_NAME}"
