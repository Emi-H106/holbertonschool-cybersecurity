#!/bin/bash

set -uo pipefail

cd "$(dirname "$0")" || exit 1

API="http://eol-api.otono.internal/api"
TODAY=$(date +%F)
TMP=$(mktemp -d) || exit 1
trap 'rm -rf "$TMP"' EXIT

log() {
    printf '%s\n' "$*" >&2
}

# Read declared component versions from Task 1.
cat 1-declared_stack.txt > "$TMP/components"

# Read the actual technology from Task 5.
actual=$(sed -n 's/^# Actual technology: //p' 5-spoofing.txt)
printf '%s\n' "$actual" >> "$TMP/components"

# Read the outputs of previous automated version tasks.
# Use saved flag outputs to avoid repeating reconnaissance.
for task in 2-frontend.sh 3-proxy.sh 4-backend.sh 6-version.sh; do
    flags="${task%.sh}.flags"

    if [[ ! -s "$flags" ]]; then
        log "Missing saved output: $flags"
        continue
    fi

    mapfile -t result < "$flags"

    case "$task" in
        2-frontend.sh)
            printf '%s\n' "${result[0]:-}" >> "$TMP/components"

            if [[ -n "${result[1]:-}" ]]; then
                dependency="${result[1]}"
                if [[ "$dependency" == */* ]]; then
                    printf '%s\n' "$dependency" >> "$TMP/components"
                else
                    printf '%s/unknown\n' "$dependency" >> "$TMP/components"
                fi
            fi
            ;;

        3-proxy.sh)
            printf '%s\n' "${result[0]:-}" >> "$TMP/components"
            ;;

        4-backend.sh)
            printf '%s/%s\n' \
                "${result[0]:-unknown}" \
                "${result[1]:-unknown}" >> "$TMP/components"
            ;;

        6-version.sh)
            component="${actual%%/*}"
            announced="${result[0]:-unknown}"
            true_version="${result[1]:-unknown}"

            log "Announced false version: $announced"
            log "Inferred true version: $true_version"

            if [[ -n "$component" ]]; then
                printf '%s/%s\n' \
                    "$component" "$true_version" >> "$TMP/components"
            fi
            ;;
    esac
done

# Read framework and language from Task 8.
sed -n 's/^# Backend framework: //p;
        s/^# Server-side language: //p' \
    8-framework.txt |
    sed 's/$/\/unknown/' >> "$TMP/components"

# Read database engine from Task 9.
sed -n 's/^# Database engine: //p' \
    9-datalayer.txt |
    sed 's/$/\/unknown/' >> "$TMP/components"

# Remove empty lines and duplicate components.
sed -i '/^[[:space:]]*$/d' "$TMP/components"
sort -u "$TMP/components" -o "$TMP/components"

# Query the local endoflife.date mirror.
while IFS=/ read -r component version; do

    case "${component,,}" in
        apache)
            product="apache-http-server"
            criticality=5
            ;;
        nginx)
            product="nginx"
            criticality=5
            ;;
        django)
            product="django"
            criticality=4
            ;;
        php)
            product="php"
            criticality=4
            ;;
        vue.js|vue)
            product="vue"
            criticality=2
            ;;
        jquery)
            product="jquery"
            criticality=2
            ;;
        werkzeug)
            product="werkzeug"
            criticality=4
            ;;
        "ruby on rails"|rails)
            product="rails"
            criticality=4
            ;;
        ruby)
            product="ruby"
            criticality=4
            ;;
        mysql)
            product="mysql"
            criticality=5
            ;;
        *)
            log "Unknown component: $component"
            continue
            ;;
    esac

    response=$(curl -fsS --connect-timeout 3 \
        --max-time 5 "$API/$product.json") || {
        log "$component: API request failed"
        sleep 1
        continue
    }

    sleep 1

    # Do not invent missing versions.
    if [[ ! "$version" =~ ^[0-9]+(\.[0-9]+)*$ ]]; then
        log "$component: version unknown"
        continue
    fi

    # Match the most specific release cycle.
    eol=$(jq -r --arg version "$version" '
        if type == "array" then
            map(select(
                (.cycle | tostring) as $cycle |
                ($version == $cycle or
                 ($version | startswith($cycle + ".")))
            ))
            | sort_by(.cycle | tostring | length)
            | last
            | .eol // empty
        else
            empty
        end
    ' <<< "$response")

    if [[ ! "$eol" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]]; then
        log "$component/$version: no EOL date"
        continue
    fi

    log "$component/$version: EOL $eol"

    # Include only components that have reached EOL.
    if [[ "$eol" < "$TODAY" || "$eol" == "$TODAY" ]]; then
        printf '%s\t%s\t%s/%s\n' \
            "$eol" "$criticality" "$component" "$version" \
            >> "$TMP/ranking"
    fi

done < "$TMP/components"

# Rank by oldest EOL date, then highest criticality.
if [[ ! -s "$TMP/ranking" ]]; then
    log "No confirmed EOL component found"
    exit 1
fi

sort -t $'\t' -k1,1 -k2,2nr "$TMP/ranking" |
    awk -F '\t' 'NR == 1 {print $3; print $1}'
    