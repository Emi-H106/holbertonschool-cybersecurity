#!/bin/bash
# Compare declared and actually loaded front-end dependencies.

set -euo pipefail

BASE="http://portal.otono.example"
EOL="http://eol-api.otono.internal/api"

fetch() {
    sleep 1
    curl -fsS --connect-timeout 5 --max-time 10 "$1"
}

html=$(fetch "$BASE")
declared=$(fetch "$BASE/static/deps.json")

declare -A versions
mismatch=""
outdated=""

while IFS= read -r resource; do
    content=$(fetch "$BASE$resource")

    banner=$(printf '%s\n' "$content" |
        grep -m1 -E '[0-9]+\.[0-9]+\.[0-9]+' || true)

    version=$(printf '%s\n' "$banner" |
        grep -oE '[0-9]+\.[0-9]+\.[0-9]+' |
        head -n 1 || true)

    [[ -n "$version" ]] || continue

    name=$(basename "$resource")
    name=${name%.js}
    name=${name%.css}
    name=${name%.min}
    name=${name%.bundle}

    case "$name" in
        chart) name="chart.js" ;;
    esac

    versions["$name"]="$version"

    expected=$(jq -r --arg name "$name" \
        '.[$name] // empty' <<< "$declared")

    if [[ -n "$expected" && "$version" != "$expected" ]]; then
        label=$(printf '%s\n' "$banner" |
            sed -nE 's@^/\*![[:space:]]*([^[:space:]]+)[[:space:]]+v?[0-9].*@\1@p')

        mismatch="${label:-$name}/$version"
    fi

done < <(
    printf '%s\n' "$html" |
        grep -oE '(src|href)="/[^"]+\.(js|css)"' |
        cut -d '"' -f 2
)

while IFS= read -r name; do
    actual="${versions[$name]:-}"
    [[ -n "$actual" ]] || continue

    latest=$(fetch "$EOL/$name.json" 2>/dev/null |
        jq -r '.[].latest // empty' 2>/dev/null |
        sort -V | tail -n 1 || true)

    [[ -n "$latest" && "$actual" != "$latest" ]] || continue

    oldest=$(printf '%s\n' "$actual" "$latest" |
        sort -V | head -n 1)

    if [[ "$oldest" == "$actual" ]]; then
        outdated="$name"
        break
    fi

done < <(jq -r 'keys_unsorted[]' <<< "$declared")

[[ -n "$mismatch" && -n "$outdated" ]] || exit 1

printf '%s\n' "$mismatch" "$outdated"
