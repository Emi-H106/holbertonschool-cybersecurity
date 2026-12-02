#!/bin/bash

set -u

log() {
    printf '[*] %s\n' "$*" >&2
}

if [[ $# -ne 3 ]]; then
    log "Usage: $0 headers.txt error1.html error2.html"
    exit 1
fi

HEADERS="$1"
ERROR1="$2"
ERROR2="$3"

# Extract the announced version.
DECLARED=$(awk '
    tolower($1) == "server:" {
        gsub(/\r/, "", $2)
        split($2, parts, "/")
        print parts[2]
        exit
    }
' "$HEADERS")

# Extract the ETag.
ETAG=$(awk '
    tolower($1) == "etag:" {
        gsub(/\r/, "", $2)
        print $2
        exit
    }
' "$HEADERS")

# Extract the Apache version from the error signatures.
extract_version() {
    grep -oE 'Apache/[0-9]+\.[0-9]+\.[0-9]+' "$1" |
        head -n 1 |
        cut -d '/' -f 2
}

VERSION1=$(extract_version "$ERROR1")
VERSION2=$(extract_version "$ERROR2")

# Compare behavioural evidence.
if [[ "$ETAG" =~ ^\"[[:xdigit:]]+-[[:xdigit:]]+-[[:xdigit:]]+\"$ ]]; then
    log "Apache-style inode-size-mtime ETag observed"
else
    log "Expected ETag format not observed"
    exit 1
fi

if grep -Fq 'IETF//DTD HTML 2.0//EN' "$ERROR1" &&
   grep -Fq 'IETF//DTD HTML 2.0//EN' "$ERROR2"; then
    log "HTML 2.0 DOCTYPE error pages observed"
else
    log "Expected error page format not observed"
    exit 1
fi

if [[ -z "$VERSION1" || "$VERSION1" != "$VERSION2" ]]; then
    log "Version evidence is missing or inconsistent"
    exit 1
fi

if [[ -z "$DECLARED" ]]; then
    log "Announced version not found"
    exit 1
fi

log "Announced version: $DECLARED"
log "Inferred version: $VERSION1"
log "Confidence: probable; exact version based on error signature"

printf '%s\n%s\n' "$DECLARED" "$VERSION1"
