#!/bin/bash
# Identify a reverse proxy through behavioural evidence.

BASE="http://portal.otono.example"

probe() {
    sleep 1
    curl -sS --connect-timeout 2 --max-time 3 \
        -i -X "$1" \
        -w '\nTTFB:%{time_starttransfer}\nHTTP_CODE:%{http_code}\n' \
        "$BASE$2"
}

header() {
    printf '%s\n' "$1" |
        tr -d '\r' |
        awk -v key="$2" '
            tolower($1) == tolower(key ":") {
                sub(/^[^:]+:[[:space:]]*/, "")
                print
                exit
            }
        '
}

status() {
    printf '%s\n' "$1" |
        sed -n 's/^HTTP_CODE://p' |
        tail -n 1
}

body() {
    printf '%s\n' "$1" |
        tr -d '\r' |
        sed '1,/^$/d'
}

timing() {
    printf '%s\n' "$1" |
        sed -n 's/^TTFB://p' |
        tail -n 1
}

get=$(probe GET "/") || exit 1
options=$(probe OPTIONS "/") || exit 1
trace=$(probe TRACE "/") || exit 1
error=$(probe GET "/nonexistent-test-page") || exit 1

get_code=$(status "$get")
options_code=$(status "$options")
trace_code=$(status "$trace")
error_code=$(status "$error")

proxy=$(header "$trace" Server)
software=${proxy%%/*}

trace_type=$(header "$trace" Content-Type)
error_type=$(header "$error" Content-Type)

trace_body=$(body "$trace")
error_body=$(body "$error")

get_time=$(timing "$get")
options_time=$(timing "$options")
trace_time=$(timing "$trace")
error_time=$(timing "$error")

printf 'GET=%s OPTIONS=%s TRACE=%s ERROR=%s\n' \
    "$get_code" "$options_code" \
    "$trace_code" "$error_code" >&2

printf 'GET=%ss OPTIONS=%ss TRACE=%ss ERROR=%ss\n' \
    "$get_time" "$options_time" \
    "$trace_time" "$error_time" >&2

awk -v g="$get_time" -v t="$trace_time" \
    'BEGIN {
        printf "GET/TRACE TTFB difference: %.6fs\n", g-t
    }' >&2

signal=""

# Compare error-response provenance.
if [[ "$trace_code" == 4* &&
      "$error_code" == 4* &&
      "$trace_type" == text/html* &&
      "$error_type" == text/plain* &&
      -n "$software" ]] &&
    grep -Fiq "$software" <<< "$trace_body" &&
    ! grep -Fiq "$software" <<< "$error_body"; then

    signal="error-page-provenance"

# Check for inconsistent HTTP method handling.
elif [[ "$options_code" == 2* &&
        "$trace_code" == 405 ]] &&
    header "$options" Allow |
    grep -Eiq '(^|[ ,])TRACE([ ,]|$)'; then

    signal="trace-method-discrepancy"
fi

# Validate the detected software and version.
if [[ ! "$proxy" =~ ^[[:alnum:]][[:alnum:]_.+-]*/[0-9][[:alnum:]_.+-]*$ ||
      -z "$signal" ]]; then
    printf 'Insufficient proxy evidence.\n' >&2
    exit 1
fi

printf '%s\n' "$proxy" "$signal"
