#!/bin/bash

set -u

readonly TARGET="legacy.otono.example"
readonly URL="http://${TARGET}"
readonly CT=3 MT=4 DELAY=0.5

TMP=$(mktemp -d) || exit 1
trap 'rm -rf "$TMP"' EXIT

log() {
    printf '[*] %s\n' "$*" >&2
}

# Execute a bounded HTTP probe.
probe() {
    local name="$1"
    shift

    sleep "$DELAY"

    curl -sS --http1.1 \
        --connect-timeout "$CT" \
        --max-time "$MT" \
        -D "$TMP/$name.h" \
        -o "$TMP/$name.b" \
        "$@" || return 1

    sed -i 's/\r$//' "$TMP/$name.h"
}

status() {
    awk 'NR == 1 {print $2}' "$TMP/$1.h"
}

header() {
    awk -v key="$2" '
        tolower($1) == tolower(key ":") {
            sub(/^[^:]+:[[:space:]]*/, "")
            print
            exit
        }
    ' "$TMP/$1.h"
}

extract_version() {
    grep -oE 'Apache/[0-9]+\.[0-9]+\.[0-9]+' "$1" |
        head -n 1 |
        cut -d '/' -f 2
}

# ---------- Baseline probe ----------

probe root "$URL/" || exit 1

SERVER=$(header root Server)
announced_false_version="${SERVER#*/}"
ETAG=$(header root ETag)

if [[ ! "$announced_false_version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    log "announced false version not found"
    exit 1
fi

log "Target host: $TARGET"
log "declared server: $SERVER"

# ---------- Legacy ETag feature ----------

ETAG_MATCH=0

if [[ "$ETAG" =~ ^\"[[:xdigit:]]+-[[:xdigit:]]+-[[:xdigit:]]+\"$ ]]; then
    ETAG_MATCH=1
    log "Legacy inode-size-mtime ETag feature observed"
else
    log "Legacy ETag feature not observed"
fi

# ---------- Error-format probe battery ----------

VERSIONS=()

for name in missing1 missing2; do
    case "$name" in
        missing1)
            path="/nonexistent-test-page"
            ;;
        missing2)
            path="/missing-verification-page"
            ;;
    esac

    probe "$name" "$URL$path" || exit 1

    if [[ "$(status "$name")" == "404" ]] &&
       grep -Fq 'IETF//DTD HTML 2.0//EN' "$TMP/$name.b"; then

        version=$(extract_version "$TMP/$name.b")

        if [[ -n "$version" ]]; then
            VERSIONS+=("$version")
            log "$name: legacy error format, Apache/$version"
        fi
    fi
done

# ---------- Conditional request feature ----------

if [[ -n "$ETAG" ]]; then
    if probe conditional -H "If-None-Match: $ETAG" "$URL/"; then
        log "Conditional request status: $(status conditional)"
    fi
fi

# ---------- Safe edge-case response ----------

if probe range -H "Range: bytes=0-9" "$URL/"; then
    log "Range edge-case status: $(status range)"
    log "Content-Range: $(header range Content-Range)"
fi

# Bug-specific exploitation is outside the engagement scope.
# No exact patch-level bug signature has been independently verified.

# ---------- Compare version evidence ----------

if [[ "${#VERSIONS[@]}" -ne 2 ]]; then
    log "Insufficient version evidence"
    exit 1
fi

if [[ "${VERSIONS[0]}" != "${VERSIONS[1]}" ]]; then
    log "Inconsistent version signatures"
    exit 1
fi

TRUE_VERSION="${VERSIONS[0]}"

if [[ "$ETAG_MATCH" -ne 1 ]]; then
    log "Legacy version-family evidence is insufficient"
    exit 1
fi

if [[ "$announced_false_version" == "$TRUE_VERSION" ]]; then
    log "No version contradiction detected"
    exit 1
fi

log "announced false version: $announced_false_version"
log "Inferred version: $TRUE_VERSION"
log "Confidence: probable"
log "Exact patch version inferred from repeated error signatures"

printf '%s\n%s\n' "$announced_false_version" "$TRUE_VERSION"
