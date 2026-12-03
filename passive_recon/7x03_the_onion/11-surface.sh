#!/bin/bash

set -uo pipefail

cd "$(dirname "$0")" || exit 1

readonly API="http://eol-api.otono.internal/api"
TODAY=$(date +%F)
NOW=$(date +%s)

log() {
    printf '%s\n' "$*" >&2
}

read_line() {
    printf '%s\n' "$1" | sed -n "${2}p"
}

read_report() {
    local file="$1"
    local field="$2"

    sed -n "s/^# ${field}: //p" "$file" | tail -n 1
}

run_task() {
    local task="$1"

    log "Running $task"
    timeout 60 bash "./$task"
}

# Collect previous task outputs.
declared_stack=$(cat 1-declared_stack.txt) || exit 1

frontend_output=$(run_task 2-frontend.sh) || exit 1
sleep 1

proxy_output=$(run_task 3-proxy.sh) || exit 1
sleep 1

backend_output=$(run_task 4-backend.sh) || exit 1
sleep 1

version_output=$(run_task 6-version.sh) || exit 1
sleep 1

eol_output=$(run_task 10-eol.sh) || exit 1

eol_component=$(read_line "$eol_output" 1)
eol_end_date=$(read_line "$eol_output" 2)

log "Task 10 EOL component: $eol_component"
log "Task 10 EOL date: $eol_end_date"

frontend=$(read_line "$frontend_output" 1)
dependency=$(read_line "$frontend_output" 2)

proxy=$(read_line "$proxy_output" 1)
proxy_signal=$(read_line "$proxy_output" 2)

backend=$(read_line "$backend_output" 1)
backend_version=$(read_line "$backend_output" 2)

actual=$(read_report 5-spoofing.txt "Actual technology")

announced_version=$(read_line "$version_output" 1)
true_version=$(read_line "$version_output" 2)

forgotten=$(read_report 7-forgotten.txt "Undeclared service")

framework=$(read_report 8-framework.txt "Backend framework")

language=$(read_report 8-framework.txt "Server-side language")

database=$(read_report 9-datalayer.txt "Database engine")

infrastructure=$(read_report 9-datalayer.txt "Infrastructure")

# Keep the inferred true version, not the spoofed version.
actual_component="${actual%%/*}"
actual="${actual_component}/${true_version}"

log "Proxy signal: $proxy_signal"
log "Announced false version: $announced_version"
log "Inferred true technology: $actual"
log "Forgotten service: $forgotten"
log "Infrastructure: $infrastructure"

# Map component names to local EOL API products.
product_name() {
    case "${1,,}" in
        apache) echo "apache-http-server" ;;
        nginx) echo "nginx" ;;
        django) echo "django" ;;
        vue|vue.js) echo "vue" ;;
        jquery) echo "jquery" ;;
        werkzeug) echo "werkzeug" ;;
        ruby\ on\ rails|rails) echo "rails" ;;
        ruby) echo "ruby" ;;
        mysql) echo "mysql" ;;
        php) echo "php" ;;
        *) echo "unknown" ;;
    esac
}

# Retrieve lifecycle data for the matching release cycle.
get_lifecycle() {
    local product="$1"
    local version="$2"
    local response

    if [[ "$product" == "unknown" ||
          ! "$version" =~ ^[0-9]+(\.[0-9]+)*$ ]]; then
        printf '%s\n' "unknown|unknown"
        return
    fi

    sleep 1

    response=$(curl -fsS \
        --connect-timeout 3 \
        --max-time 5 \
        "$API/$product.json") || {
        printf '%s\n' "unknown|unknown"
        return
    }

    jq -r --arg version "$version" '
        if type == "array" then
            map(select(
                (.cycle | tostring) as $cycle |
                ($version == $cycle or
                 ($version | startswith($cycle + ".")))
            ))
            | sort_by(.cycle | tostring | length)
            | last
            | if . == null then
                "unknown|unknown"
              else
                [
                    (if .eol == null then
                        "unknown"
                     else
                        (.eol | tostring)
                     end),
                    (.releaseDate // "unknown")
                ] | join("|")
              end
        else
            "unknown|unknown"
        end
    ' <<< "$response"
}

# EOL score: unsupported, supported or unknown.
eol_score() {
    local eol="$1"

    case "$eol" in
        false)
            echo 0
            ;;
        true)
            echo 5
            ;;
        unknown)
            echo 3
            ;;
        *)
            if [[ "$eol" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]]; then
                if [[ "$eol" < "$TODAY" || "$eol" == "$TODAY" ]]; then
                    echo 5
                else
                    echo 0
                fi
            else
                echo 3
            fi
            ;;
    esac
}

# Release-cycle age as a version recency indicator.
recency_score() {
    local release_date="$1"
    local release_epoch
    local age

    if [[ "$release_date" == "unknown" ]]; then
        echo 3
        return
    fi

    release_epoch=$(date -d "$release_date" +%s 2>/dev/null) || {
        echo 3
        return
    }

    age=$(( (NOW - release_epoch) / 86400 ))

    if (( age >= 3650 )); then
        echo 5
    elif (( age >= 1825 )); then
        echo 4
    elif (( age >= 1095 )); then
        echo 3
    elif (( age >= 365 )); then
        echo 2
    else
        echo 1
    fi
}

# Weighted composite priority score.
calculate_score() {
    local exposure="$1"
    local criticality="$2"
    local eol="$3"
    local recency="$4"

    echo "$((exposure * 6 +
             criticality * 6 +
             eol * 5 +
             recency * 3))"
}

# Store components and avoid duplicate findings.
declare -A components
declare -A layers
declare -A exposures
declare -A criticalities

add_component() {
    local finding="$1"
    local layer="$2"
    local exposure="$3"
    local criticality="$4"
    local component
    local version
    local key

    [[ -n "$finding" ]] || return

    if [[ "$finding" == */* ]]; then
        component="${finding%%/*}"
        version="${finding#*/}"
    else
        component="$finding"
        version="unknown"
    fi

    key="${component,,}"

    components["$key"]="$component/$version"
    layers["$key"]="$layer"
    exposures["$key"]="$exposure"
    criticalities["$key"]="$criticality"
}

# Layer 1: declared stack and frontend.
while IFS= read -r finding; do
    case "${finding,,}" in
        django/*)
            # Declaration contradicted by backend evidence.
            log "Unverified declaration excluded: $finding"
            ;;
        *)
            add_component "$finding" 1 5 4
            ;;
    esac
done <<< "$declared_stack"

add_component "$frontend" 1 5 2
add_component "$dependency" 1 5 2

# Layer 2: reverse proxy and backend.
add_component "$proxy" 2 5 5
add_component "$backend/$backend_version" 2 4 4

# Layer 3: spoofing and inferred true version.
add_component "$actual" 3 5 5

# Layer 4: forgotten service and application stack.
if [[ -n "$forgotten" ]]; then
    add_component "$forgotten" 4 5 4
    add_component "$framework" 4 4 4
    add_component "$language" 4 3 3
    add_component "$database" 4 3 5
fi

# Layer 5: lifecycle and composite risk analysis.
best_score=-1
best_component=""
best_layer=""

while IFS= read -r key; do
    finding="${components[$key]}"

    component="${finding%%/*}"
    version="${finding#*/}"

    layer="${layers[$key]}"
    exposure="${exposures[$key]}"
    criticality="${criticalities[$key]}"

    product=$(product_name "$component")

    lifecycle=$(get_lifecycle "$product" "$version")

    IFS='|' read -r eol_date release_date <<< "$lifecycle"

    # Incorporate the EOL finding from Task 10.
    if [[ "${finding,,}" == "${eol_component,,}" ]]; then
        log "Cross-referencing Task 10 EOL finding: $finding"

        if [[ "$eol_date" != "unknown" &&
            "$eol_date" != "$eol_end_date" ]]; then
            log "WARNING: EOL evidence differs for $finding"
        elif [[ "$eol_date" == "unknown" ]]; then
            eol_date="$eol_end_date"
        fi
    fi

    eol=$(eol_score "$eol_date")
    recency=$(recency_score "$release_date")

    score=$(calculate_score \
        "$exposure" \
        "$criticality" \
        "$eol" \
        "$recency")

    log "$finding | Layer$layer | exposure=$exposure | criticality=$criticality | EOL=$eol_date ($eol) | recency=$recency | score=$score"

    if (( score > best_score )); then
        best_score="$score"
        best_component="$component"
        best_layer="$layer"
    fi

done < <(printf '%s\n' "${!components[@]}" | sort)

if [[ -z "$best_component" ]]; then
    log "No component could be evaluated"
    exit 1
fi

log "Highest priority: $best_component ($best_score/100)"

# Print exactly one flag to stdout.
printf '%s:Layer%s\n' "$best_component" "$best_layer"
