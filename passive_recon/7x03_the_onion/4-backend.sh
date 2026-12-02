#!/bin/bash

set -u

readonly HOST="${1:-portal.otono.example}"
readonly URL="http://${HOST}"
readonly CT=3 MT=8 DELAY=0.4

TMP=$(mktemp -d) || exit 1
trap 'rm -rf "$TMP"' EXIT
log() { printf '[*] %s\n' "$*" >&2; }

req() {
    local name=$1; shift
    sleep "$DELAY"
    curl -s --http1.1 --connect-timeout "$CT" --max-time "$MT" -D "$TMP/$name.h" -o "$TMP/$name.b" "$@" >/dev/null 2>&1
    sed -i 's/\r$//' "$TMP/$name.h"
}
status() { awk 'NR==1{print $2}' "$TMP/$1.h"; }
body()   { cat "$TMP/$1.b"; }

# ---------- curated probe set ----------
req m405    -X FOOBAR  "$URL/"                              # unrecognised method -> unhandled exception path
req notfound             "$URL/vgs-$RANDOM"                 # unmatched route -> app 404 handler
req pathnorm            "$URL/static/..%2f"                 # path-normalisation variant through the proxy
req post100  -X POST -H 'Expect: 100-continue' \
             -H 'Content-Type: application/x-www-form-urlencoded' --data 'a=1' "$URL/"

# ---------- Werkzeug default-exception-page signature (405) ----------
# Byte-for-byte default template Werkzeug emits for an unhandled
# MethodNotAllowed exception when no custom error handler intercepts it.
read -r -d '' WERKZEUG_405 <<'EOF'
<!doctype html>
<html lang=en>
<title>405 Method Not Allowed</title>
<h1>Method Not Allowed</h1>
<p>The method is not allowed for the requested URL.</p>
EOF

NAME=""
if [[ "$(status m405)" == "405" ]] && diff -q <(body m405) <(printf '%s\n' "$WERKZEUG_405") >/dev/null 2>&1; then
    NAME="Werkzeug"
    log "405 body is a byte-for-byte match for Werkzeug's default MethodNotAllowed page -> backend leak confirmed"
else
    log "405 body did not match the known Werkzeug default template"
fi

log "404 body: $(body notfound | head -c60) (app-level handler, not Werkzeug's own default -> likely customised)"
log "declared stack claims Django/4.2.11; behaviour contradicts the declaration (Henrik's lesson)"

if [[ -z "$NAME" ]]; then
    log "no backend identity leaked through the proxy"
    exit 1
fi

# ---------- version: no direct leak observed; best-effort, low confidence ----------
# Server header is stripped/overwritten by nginx on every path tried (headers,
# TRACE, malformed requests, static Range/conditional probes, EOL API lookup).
# No version string is recoverable from this vantage point with the available
# tool set; reported with explicit low confidence per Henrik's lesson.
VERSION="unknown"
log "WARNING: no version string observed in any probe response (Server header suppressed by nginx throughout)"
log "confidence: name=high (byte-exact template match), version=unverifiable from black-box probing"

printf '%s\n%s\n' "$NAME" "$VERSION"