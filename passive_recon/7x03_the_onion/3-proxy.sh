
#!/bin/bash
# Identify a reverse proxy using behavioural evidence.

set -euo pipefail

BASE="http://portal.otono.example"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

probe() {
    local method="$1"
    local path="$2"
    local name="$3"

    sleep 1

    curl -sS --connect-timeout 3 --max-time 5 \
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

probe GET "/" get
probe OPTIONS "/" options
probe TRACE "/" trace
probe GET "/nonexistent-test-page" error
probe GET "/static/css/bootstrap.min.css" static

get_code=$(status get)
options_code=$(status options)
trace_code=$(status trace)
error_code=$(status error)

proxy=$(header trace Server)
software=${proxy%%/*}

trace_type=$(header trace Content-Type)
error_type=$(header error Content-Type)

# Compare response timings.
awk '{print FILENAME ": TTFB=" $2 "s"}' \
    "$TMP"/*.metrics >&2

awk 'FNR == 1 {t[FILENAME] = $2}
    END {
        for (f in t)
            for (g in t)
                if (f < g)
                    printf "%s vs %s: %.6fs\n",
                        f, g, t[f] - t[g]
    }' "$TMP"/*.metrics >&2

printf 'GET=%s OPTIONS=%s TRACE=%s ERROR=%s\n' \
    "$get_code" "$options_code" \
    "$trace_code" "$error_code" >&2

signal=""

# Compare the provenance of the two error responses.
if [[ "$get_code" == 200 &&
      "$options_code" == 200 &&
      "$trace_code" == 405 &&
      "$error_code" == 404 &&
      "$trace_type" == text/html* &&
      "$error_type" == text/plain* &&
      -n "$software" ]] &&
    grep -Fiq "$software" "$TMP/trace.body" &&
    ! grep -Fiq "$software" "$TMP/error.body"; then

    signal="error-page-provenance"
fi

# Validate the detected software/version.
if [[ ! "$proxy" =~ ^[[:alnum:]][[:alnum:]_.+-]*/[0-9][[:alnum:]_.+-]*$ ||
      -z "$signal" ]]; then
    printf 'Insufficient proxy evidence.\n' >&2
    exit 1
fi

printf '%s\n' "$proxy" "$signal"
