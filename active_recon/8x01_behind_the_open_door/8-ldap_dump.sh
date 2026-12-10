#!/bin/bash

TARGET="${1:-${LDAP_TARGET:-directory.carmichael.lab}}"
BASE_DN="dc=carmichael,dc=local"

# Dump the full directory census from the base DN: users, groups, OUs and computers
USERS=$(ldapsearch -x -H "ldap://${TARGET}" \
    -b "${BASE_DN}" \
    "(objectClass=inetOrgPerson)" dn employeeType 2>/dev/null)

GROUPS_DUMP=$(ldapsearch -x -H "ldap://${TARGET}" \
    -b "${BASE_DN}" \
    "(|(objectClass=groupOfNames)(objectClass=group)(objectClass=posixGroup))" dn cn member 2>/dev/null)

OUS=$(ldapsearch -x -H "ldap://${TARGET}" \
    -b "${BASE_DN}" \
    "(objectClass=organizationalUnit)" dn 2>/dev/null)

COMPUTERS=$(ldapsearch -x -H "ldap://${TARGET}" \
    -b "${BASE_DN}" \
    "(|(objectClass=device)(objectClass=computer))" dn 2>/dev/null)

USER_COUNT=$(echo "${USERS}" | grep -c "^dn:")

ADMIN_GROUPS=$(echo "${GROUPS_DUMP}" | grep "^cn:" | awk '{print $2}' | grep -i "admin")

GROUP_NAME=""
for group in ${ADMIN_GROUPS}; do
    GROUP_DN=$(echo "${GROUPS_DUMP}" \
        | awk -v g="cn: ${group}" '
            $0 == g {print prev}
            {prev=$0}
        ')
    GROUP_DN=$(echo "${GROUP_DN}" | grep "^dn:" | sed 's/^dn: //')

    # Forward membership: the group's own member attribute
    FORWARD_MEMBERS=$(echo "${GROUPS_DUMP}" \
        | awk -v g="cn: ${group}" '
            $0 == g {flag=1}
            flag && /^member:/ {print}
            flag && /^$/ {flag=0}
        ' \
        | sed 's/^member: //')

    # Reverse membership: users whose own memberOf attribute names this group
    REVERSE_MEMBERS=$(ldapsearch -x -H "ldap://${TARGET}" \
        -b "${BASE_DN}" \
        "(memberOf=${GROUP_DN})" dn 2>/dev/null \
        | grep "^dn:" | sed 's/^dn: //')

    ALL_MEMBERS=$(printf '%s\n%s\n' "${FORWARD_MEMBERS}" "${REVERSE_MEMBERS}")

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
    done <<< "${ALL_MEMBERS}"

    if [[ "${ACTIVE_FOUND}" -eq 1 ]]; then
        GROUP_NAME="${group}"
        break
    fi
done

echo "${USER_COUNT}"
echo "${GROUP_NAME}"
