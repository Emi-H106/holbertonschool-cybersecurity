#!/bin/bash

set -u

readonly TARGET="legacy.otono.example"
readonly URL="http://${TARGET}"
readonly CT=3 MT=5 DELAY=1

TMP=$(mktemp -d) || exit 1
trap 'rm -rf "$TMP"' EXIT

log() {
    printf '[*] %s\n' "$*" >&2
}

# Send bounded HTTP requests to the target host.
req() {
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

# Collect behavioural evidence.
req root "$URL/" || exit 1
req missing1 "$URL/nonexistent-test-page" || exit 1
req missing2 "$URL/missing-verification-page" || exit 1

# Extract the announced version.
DECLARED=$(awk '
    tolower($1) == "server:" {
        split($2, parts, "/")
        print parts[2]
        exit
    }
' "$TMP/root.h")

# Extract the ETag.
ETAG=$(awk '
    tolower($1) == "etag:" {
        print $2
        exit
    }
' "$TMP/root.h")

# Extract the version from Apache error signatures.
extract_version() {
    grep -oE 'Apache/[0-9]+\.[0-9]+\.[0-9]+' "$1" |
        head -n 1 |
        cut -d '/' -f 2
}

VERSION1=$(extract_version "$TMP/missing1.b")
VERSION2=$(extract_version "$TMP/missing2.b")

# Check HTTP response codes.
if [[ "$(status missing1)" != "404" ||
      "$(status missing2)" != "404" ]]; then
    log "Expected 404 responses not observed"
    exit 1
fi

# Check the legacy Apache ETag format.
if [[ "$ETAG" =~ ^\"[[:xdigit:]]+-[[:xdigit:]]+-[[:xdigit:]]+\"$ ]]; then
    log "Apache-style inode-size-mtime ETag observed"
else
    log "Expected ETag format not observed"
    exit 1
fi

# Check the legacy error-page format.
if grep -Fq 'IETF//DTD HTML 2.0//EN' "$TMP/missing1.b" &&
   grep -Fq 'IETF//DTD HTML 2.0//EN' "$TMP/missing2.b"; then
    log "HTML 2.0 DOCTYPE error pages observed"
else
    log "Expected error page format not observed"
    exit 1
fi

# Compare the version evidence.
if [[ -z "$VERSION1" || "$VERSION1" != "$VERSION2" ]]; then
    log "Version evidence missing or inconsistent"
    exit 1
fi

if [[ -z "$DECLARED" ]]; then
    log "Announced version not found"
    exit 1
fi

if [[ "$DECLARED" == "$VERSION1" ]]; then
    log "No version contradiction detected"
    exit 1
fi

log "Target host: $TARGET"
log "Announced version: $DECLARED"
log "Inferred version: $VERSION1"
log "Confidence: probable; supported by behavioural evidence"

printf '%s\n%s\n' "$DECLARED" "$VERSION1"
