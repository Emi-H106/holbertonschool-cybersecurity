#!/bin/bash

set -uo pipefail

cd "$(dirname "$0")" || exit 1

API="http://eol-api.otono.internal/api"
TODAY=$(date +%F)
TMP=$(mktemp -d) || exit 1
trap 'rm -rf "$TMP"' EXIT

# Read component versions from previous findings.
cat 1-declared_stack.txt > "$TMP/components"

sed -n 's/^# Actual technology: //p' \
    5-spoofing.txt >> "$TMP/components"

# Read components whose versions remain unknown.
sed -n 's/^# Backend framework: //p;
        s/^# Server-side language: //p' \
    8-framework.txt |
    sed 's/$/\/unknown/' >> "$TMP/components"

sed -n 's/^# Database engine: //p' \
    9-datalayer.txt |
    sed 's/$/\/unknown/' >> "$TMP/components"

sort -u "$TMP/components" -o "$TMP/components"

# Query the local endoflife.date mirror.
while IFS=/ read -r component version; do
    case "${component,,}" in
        apache) product="apache-http-server"; criticality=5 ;;
        nginx) product="nginx"; criticality=5 ;;
        django) product="django"; criticality=4 ;;
        php) product="php"; criticality=4 ;;
        vue.js|vue) product="vue"; criticality=2 ;;
        jquery) product="jquery"; criticality=2 ;;
        werkzeug) product="werkzeug"; criticality=4 ;;
        "ruby on rails") product="rails"; criticality=4 ;;
        ruby) product="ruby"; criticality=4 ;;
        mysql) product="mysql"; criticality=5 ;;
        *) continue ;;
    esac

    response=$(curl -fsS --connect-timeout 3 \
        --max-time 5 "$API/$product.json") || continue

    sleep 1

    if [[ ! "$version" =~ ^[0-9]+(\.[0-9]+)*$ ]]; then
        echo "$component: version unknown" >&2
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
        echo "$component/$version: no EOL date" >&2
        continue
    fi

    echo "$component/$version: EOL $eol" >&2

    if [[ "$eol" < "$TODAY" || "$eol" == "$TODAY" ]]; then
        printf '%s\t%s\t%s/%s\n' \
            "$eol" "$criticality" "$component" "$version" \
            >> "$TMP/ranking"
    fi
done < "$TMP/components"

# Rank by oldest EOL date, then highest criticality.
if [[ ! -s "$TMP/ranking" ]]; then
    echo "No confirmed EOL component found" >&2
    exit 1
fi

sort -t $'\t' -k1,1 -k2,2nr "$TMP/ranking" |
    head -n 1 |
    awk -F '\t' '{print $3; print $1}'
