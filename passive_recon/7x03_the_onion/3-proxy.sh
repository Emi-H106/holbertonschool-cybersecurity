#!/bin/bash
# Identify a reverse proxy through behavioural evidence.

set -euo pipefail

BASE="http://portal.otono.example"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

probe() {
    local method="$1"
    local path="$2"
    local name="$3"

    sleep 1

    curl -sS --connect-timeout 5 --max-time 10 \
        -X "$method" \
        -D "$TMP/$name.headers" \
        -o "$TMP/$name.body" \
        -w '%{http_code} %{time_starttransfer}\n' \
        "$BASE$path" > "$TMP/$name.metrics"
}

header() {
    awk -v key="$2" '
        tolower($1) == tolower(key ":") {
            sub(/^[^:]+:[[:space:]]*/, "")
            sub(/\r$/, "")
            print
            exit
        }
    ' "$TMP/$1.headers"
}

status() {
    awk '{print $1}' "$TMP/$1.metrics"
}

ttfb() {
    awk '{print $2}' "$TMP/$1.metrics"
}

# Collect method and error-page evidence.
probe GET "/" get
probe OPTIONS "/" options
probe TRACE "/" trace
probe GET "/nonexistent-test-page" error
probe GET "/static/css/bootstrap.min.css" static

# Repeat timing measurements.
for i in 1 2 3; do
    probe GET "/" "page_$i"
    probe GET "/static/css/bootstrap.min.css" "css_$i"
done

page_avg=$(awk '{sum += $2} END {print sum/NR}' \
    "$TMP"/page_*.metrics)

css_avg=$(awk '{sum += $2} END {print sum/NR}' \
    "$TMP"/css_*.metrics)

# Evaluate collected responses.
get_code=$(status get)
options_code=$(status options)
trace_code=$(status trace)
error_code=$(status error)

trace_type=$(header trace Content-Type)
error_type=$(header error Content-Type)

trace_conn=$(header trace Connection)
error_conn=$(header error Connection)

proxy=$(header trace Server)
get_server=$(header get Server)
error_server=$(header error Server)

software=${proxy%%/*}

# Diagnostics go to stderr.
printf 'GET: %s\n' "$get_code" >&2
printf 'OPTIONS: %s\n' "$options_code" >&2
printf 'TRACE: %s\n' "$trace_code" >&2
printf 'Missing page: %s\n' "$error_code" >&2
printf 'TRACE content type: %s\n' "$trace_type" >&2
printf '404 content type: %s\n' "$error_type" >&2
printf 'TRACE connection: %s\n' "$trace_conn" >&2
printf '404 connection: %s\n' "$error_conn" >&2
printf 'Average page TTFB: %ss\n' "$page_avg" >&2
printf 'Average CSS TTFB: %ss\n' "$css_avg" >&2

signal=""

# Confirm distinct error-page provenance.
if [[ "$get_code" == "200" &&
      "$options_code" == "200" &&
      "$trace_code" == "405" &&
      "$error_code" == "404" &&
      "$trace_type" == text/html* &&
      "$error_type" == text/plain* &&
      "$trace_conn" == "close" &&
      "$error_conn" == "keep-alive" &&
      "$proxy" == "$get_server" &&
      "$proxy" == "$error_server" &&
      "$proxy" == */* ]] &&
    cmp -s "$TMP/get.body" "$TMP/options.body" &&
    grep -Fiq "<center>$software</center>" "$TMP/trace.body" &&
    ! grep -Fiq "$software" "$TMP/error.body"; then

    signal="error-page-provenance"
fi

# Do not print unsupported conclusions.
if [[ -z "$signal" || -z "$proxy" ]]; then
    printf 'Insufficient proxy evidence.\n' >&2
    exit 1
fi

printf '%s\n' "$proxy" "$signal"
