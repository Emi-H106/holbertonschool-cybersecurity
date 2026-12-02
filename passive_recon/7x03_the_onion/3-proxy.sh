#!/usr/bin/env bash

set -u

readonly HOST="${1:-portal.otono.example}"
readonly URL="http://${HOST}"
readonly CT=3 MT=8 DELAY=0.4 SAMPLES=3
readonly SIG_RE='(nginx|openresty|[Tt]engine|Apache|HAProxy|[Vv]arnish|[Tt]raefik|[Ee]nvoy|Caddy|[Ss]quid|lighttpd|ApacheTrafficServer|ATS|Pound|Tomcat|Jetty|gunicorn|Werkzeug|Kestrel|Microsoft-IIS)[/ ]v?[0-9]+(\.[0-9]+)+'

TMP=$(mktemp -d) || exit 1
trap 'rm -rf "$TMP"' EXIT

log() { printf '[*] %s\n' "$*" >&2; }

# probe NAME [curl args...] -> NAME.h (headers), NAME.b (body), NAME.m (status ttfb)
probe() {
    local name=$1; shift
    sleep "$DELAY"
    touch "$TMP/$name.raw" "$TMP/$name.b"
    curl -s --http1.1 --connect-timeout "$CT" --max-time "$MT" \
         -D "$TMP/$name.raw" -o "$TMP/$name.b" \
         -w '%{http_code} %{time_starttransfer}\n' "$@" >"$TMP/$name.m" 2>/dev/null
    tr -d '\r' <"$TMP/$name.raw" >"$TMP/$name.h"
    log "$(printf '%-7s %s' "$name" "$(cat "$TMP/$name.m")")"
}

status()      { cut -d' ' -f1 "$TMP/$1.m"; }
hval()        { grep -i "^$2:" "$TMP/$1.h" | tail -n1 | cut -d: -f2- | sed 's/^[[:space:]]*//'; }
normalize()   { grep -oE "$SIG_RE" | sed -E 's#[ /]v?#/#'; }
body_sigs()   { normalize <"$TMP/$1.b" | sort -u; }
header_sigs() { grep -iE '^(server|via|x-powered-by|x-cache|x-varnish|x-served-by):' "$TMP/$1.h" | normalize; }
horder()      { awk -F: 'NR>1 && NF>1 {print tolower($1)}' "$TMP/$1.h"; }
shared_order(){ grep -Fxf <(horder "$2") <(horder "$1") | paste -sd, -; }
avg_ttfb()    { cat "$@" | awk '{s+=$2; n++} END {printf "%.4f", n ? s/n : 0}'; }
# Error-page template fingerprint: content type + body skeleton with the
# status code and reason phrase stripped, so 400/405 pages from the same
# engine hash identically while a different engine's page does not.
tmpl() {
    printf '%s|%s' "$(hval "$1" content-type | cut -d';' -f1)" \
        "$(sed -E 's/[0-9]{3}[^<]*//g' "$TMP/$1.b" | tr -d '[:space:]' | md5sum | cut -c1-8)"
}

# ---------- probe battery ----------
RAND_PATH="/vgs-probe-$RANDOM$RANDOM"
probe base  "$URL/"
probe opt   -X OPTIONS "$URL/"
probe trace -X TRACE   "$URL/"
for i in $(seq 1 "$SAMPLES"); do
    probe "nf$i"  "$URL$RAND_PATH"          # routed to backend (dynamic 404)
    probe "bad$i" -H 'Host:' "$URL/"        # answered by front tier (400)
done

# ---------- proxy identification ----------
{ header_sigs bad1; body_sigs bad1; header_sigs trace; body_sigs trace;
  grep -i '^via:' "$TMP/base.h" | normalize; } >"$TMP/proxy.sig"
{ body_sigs nf1; grep -i '^x-powered-by:' "$TMP/nf1.h" | normalize; } >"$TMP/back.sig"

PROXY=$(grep -vFxf "$TMP/back.sig" "$TMP/proxy.sig" | sort | uniq -c | sort -rn | awk 'NR==1 {print $2}')
[[ -z "$PROXY" ]] && PROXY=$(sort "$TMP/proxy.sig" | uniq -c | sort -rn | awk 'NR==1 {print $2}')
log "proxy-side signatures:   $(paste -sd' ' "$TMP/proxy.sig")"
log "backend-side signatures: $(paste -sd' ' "$TMP/back.sig")"

# ---------- behavioural signals ----------
allow=$(hval opt allow)
srv_base=$(hval base server); srv_trace=$(hval trace server)
t_trace=$(tmpl trace); t_bad=$(tmpl bad1); t_nf=$(tmpl nf1)

# TRACE handled by a different tier than OPTIONS: OPTIONS reaches the app,
# TRACE is refused with the front tier's own error template.
trace_disc=0
[[ "$allow" == *TRACE* && "$(status trace)" != 200 ]] && trace_disc=1
[[ -n "$srv_trace" && "$srv_trace" != "$srv_base" ]] && trace_disc=1
[[ "$(status opt)" != "$(status trace)" && "$t_trace" == "$t_bad" && "$t_trace" != "$t_nf" ]] && trace_disc=1

# Front-tier error pages and application error pages come from different engines.
err_prov=0
[[ "$t_bad" != "$t_nf" ]] && err_prov=1

hdr_order=0
o1=$(shared_order bad1 nf1); o2=$(shared_order nf1 bad1)
[[ -n "$o1" && -n "$o2" && "$o1" != "$o2" ]] && hdr_order=1

t_front=$(avg_ttfb "$TMP"/bad*.m); t_back=$(avg_ttfb "$TMP"/nf*.m)
timing=$(awk -v f="$t_front" -v b="$t_back" 'BEGIN {print (b > f*3 && b-f > 0.05) ? 1 : 0}')

log "OPTIONS $(status opt) Allow='${allow:-<none>}' | TRACE $(status trace)"
log "templates: trace=$t_trace 400=$t_bad 404=$t_nf"
log "header order 400: $o1 | 404: $o2"
log "avg TTFB front=${t_front}s backend=${t_back}s"
log "signals: trace=$trace_disc error=$err_prov order=$hdr_order timing=$timing"

SIGNAL=""
for pair in "trace-method-discrepancy:$trace_disc" "error-page-provenance:$err_prov" \
            "header-order-mismatch:$hdr_order" "timing-anomaly:$timing"; do
    [[ "${pair##*:}" == 1 ]] && { SIGNAL=${pair%%:*}; break; }
done

if [[ -z "$PROXY" || -z "$SIGNAL" ]]; then
    log "insufficient evidence (proxy='$PROXY' signal='$SIGNAL')"
    exit 1
fi

printf '%s\n%s\n' "$PROXY" "$SIGNAL"
