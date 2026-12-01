#!/bin/bash
# Extract and compare declared and observed versions.

TARGET="http://legacy.otono.example"

declared=$(tr -d '\r' < declared-response.txt |
    sed -nE 's/^Server: [^/]+\/([0-9.]+).*$/\1/Ip' |
    head -n 1)

actual=$(grep -oE 'Apache/[0-9]+(\.[0-9]+)+' \
    error-response.txt |
    head -n 1 |
    cut -d '/' -f 2)

if [[ -z "$declared" || -z "$actual" ]]; then
    echo "Insufficient version evidence." >&2
    exit 1
fi

printf '%s\n' "$declared" "$actual"