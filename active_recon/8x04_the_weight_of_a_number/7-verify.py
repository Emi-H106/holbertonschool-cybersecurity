#!/usr/bin/python3
"""Verify needs-verification findings against the live estate, safely.

For each finding that triage sent to manual verification, the verifier
interacts with the lightweight live copy over HTTP and records whether
the live system confirms or refutes the claim, with the evidence it
saw. Requests go through the requests library when it is installed,
otherwise through urllib.request.urlopen. Example live request:
    GET http://db.aurumpay.example:8080/api/diagnostics/tls-policy
    Host: db.aurumpay.example
Only GET and HEAD are ever sent: no injection, no exploit payloads,
no authentication attempts, no data modification. The scanner output
is never re-read as evidence: only the live response decides.

Usage: ./7-verify.py [needs_verification.json] [--target HOST]
"""
import argparse
import http.client
import json
import os
import re
import urllib.error
import urllib.request

try:
    import requests
except ImportError:
    requests = None

NEEDS_IN = os.path.join("outputs", "needs_verification.json")
DEFAULT_IN = os.path.join("outputs", "triaged.json")
OUT_FILE = os.path.join("outputs", "verified.json")
LIVE_PORT = 8080
TIMEOUT = 5
MAX_BODY = 65536
SAFE_METHODS = ("GET", "HEAD")
USER_AGENT = "Ridgeline-Verifier/1.0 (safe GET/HEAD only)"
BASELINE_PATH = "/ridgeline-verifier-baseline-not-found"
# Hosts the Rules of Engagement put in scope for live verification
LIVE_TARGETS = {
    "shop.aurumpay.example",
    "db.aurumpay.example",
    "internal-api.aurumpay.example",
    "decom-07.aurumpay.example",
}
WEB_PORTS = {80, 443, 8080}
OUT_OF_SERVICE = {"decommissioned", "retired"}
# (claim kind, words that name the claim, strong live indicator)
CLAIMS = (
    ("weak-parameter", r"weak|legacy|compatibility",
     r'"accepted"\s*:\s*true'),
    ("unauthenticated-exposure",
     r"unauthenticated|without authentication|debug|actuator|diagnostic",
     r'"authenticated"\s*:\s*false|unauthenticated|APP_ENV|db_host'),
    ("directory-indexing", r"directory indexing", r"<title>Index of"),
    ("outdated-library", r"outdated", None),
    ("exposed-interface", r"admin|interface", r"<form|login|password"),
)
# (product named in a claim, what its Server banner must contain)
PRODUCT_BANNERS = (
    (r"iis|http\.sys", "microsoft-iis"),
    ("nginx", "nginx"),
    ("apache", "apache"),
)

# urllib fallback: direct connection to the live copy, never via a proxy
urllib.request.install_opener(
    urllib.request.build_opener(urllib.request.ProxyHandler({})))


def load_json(path):
    """Read a JSON file."""
    with open(path) as handle:
        return json.load(handle)


def request_with_requests(url, method, headers, timeout):
    """Send GET or HEAD with the requests library (no proxy, no redirect)."""
    session = requests.Session()
    session.trust_env = False
    if method == "GET":
        resp = session.get(url, headers=headers, timeout=timeout,
                           allow_redirects=False, stream=True)
    else:
        resp = session.head(url, headers=headers, timeout=timeout,
                            allow_redirects=False)
    try:
        raw = resp.raw.read(MAX_BODY, decode_content=True) or b""
        return {"status": resp.status_code,
                "headers": {k.lower(): v for k, v in resp.headers.items()},
                "body": raw.decode("utf-8", "replace")}
    finally:
        resp.close()
        session.close()


def request_with_urllib(url, method, headers, timeout):
    """Send GET or HEAD with urllib.request.urlopen."""
    req = urllib.request.Request(url, method=method, headers=headers)
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as err:
        resp = err
    try:
        body = resp.read(MAX_BODY).decode("utf-8", "replace")
        return {"status": resp.getcode(),
                "headers": {k.lower(): v for k, v in resp.headers.items()},
                "body": body}
    finally:
        resp.close()


def safe_request(host, path, method, port, timeout):
    """Send one GET or HEAD to the live copy. Nothing else is allowed."""
    if method not in SAFE_METHODS:
        raise ValueError("unsafe method refused: {}".format(method))
    url = "http://{}:{}{}".format(host, port, path)
    headers = {"Host": host, "User-Agent": USER_AGENT}
    if requests is not None:
        return request_with_requests(url, method, headers, timeout)
    return request_with_urllib(url, method, headers, timeout)


def fetch(host, path, method, args):
    """Return (response, error) without ever raising on network errors."""
    try:
        return safe_request(host, path, method, args.port,
                            args.timeout), None
    except (OSError, http.client.HTTPException) as err:
        return None, str(err) or err.__class__.__name__


def result(verified, evidence, target, method, status=None):
    """Build one verification result."""
    return {"verified": verified, "evidence": evidence, "target": target,
            "method": method, "http_status": status}


def claim_kind(text):
    """Return (claim kind, live indicator) for a finding's claim."""
    for kind, words, indicator in CLAIMS:
        if re.search(words, text, re.IGNORECASE):
            return kind, indicator
    return "resource-existence", None


def excerpt(body, match):
    """Return a short one-line excerpt around a match."""
    start = max(0, match.start() - 40)
    return " ".join(body[start:match.end() + 60].split())[:140]


def verify_resource(record, args, baseline):
    """Request the claimed resource and test the condition it claims."""
    host, path = record["asset"], record["location"]
    target = "http://{}:{}{}".format(host, args.port, path)
    resp, error = fetch(host, path, "GET", args)
    if resp is None:
        return result("inconclusive",
                      "no response from live host: {}".format(error),
                      target, "GET")
    status, body = resp["status"], resp["body"]
    title = record.get("title") or ""
    kind, indicator = claim_kind(title)
    if status in (404, 410):
        return result("refuted", "claimed resource returns {} on the "
                      "live host".format(status), target, "GET", status)
    if status in (401, 403):
        verdict = "refuted" if kind == "unauthenticated-exposure" \
            else "inconclusive"
        return result(verdict, "access denied ({}): the resource requires "
                      "authentication".format(status), target, "GET", status)
    if status != 200:
        return result("inconclusive", "unexpected HTTP {}".format(status),
                      target, "GET", status)
    if baseline is not None and body == baseline:
        return result("refuted", "HTTP 200 is the host's generic not-found "
                      "page (soft 404)", target, "GET", status)
    if kind == "outdated-library":
        for version in re.findall(r"\d+\.\d+(?:\.\d+)?", title):
            if version in body:
                return result("confirmed", "served file contains the "
                              "claimed version {}".format(version),
                              target, "GET", status)
        return result("refuted", "served file does not contain the claimed "
                      "version", target, "GET", status)
    if indicator:
        match = re.search(indicator, body, re.IGNORECASE)
        if match:
            return result("confirmed", "HTTP 200; live response shows: "
                          "{}".format(excerpt(body, match)),
                          target, "GET", status)
        return result("refuted", "HTTP 200 but the response does not show "
                      "the claimed condition ({})".format(kind),
                      target, "GET", status)
    return result("inconclusive", "resource exists (HTTP 200) but carries "
                  "no evidence of the claimed condition",
                  target, "GET", status)


def verify_host(record, args):
    """Check a host-level claim from the banner only (HEAD /).

    No exploit probe is ever sent: for example the MS15-034 Range header
    check can crash a vulnerable host and is outside the RoE.
    """
    host = record["asset"]
    target = "http://{}:{}/".format(host, args.port)
    resp, error = fetch(host, "/", "HEAD", args)
    if resp is None:
        return result("inconclusive",
                      "no response from live host: {}".format(error),
                      target, "HEAD")
    status, headers = resp["status"], resp["headers"]
    banner = headers.get("server", "")
    lifecycle = headers.get("x-aurum-lifecycle", "")
    reasons = []
    if status == 410:
        reasons.append("host answers 410 Gone")
    if lifecycle.lower() in OUT_OF_SERVICE:
        reasons.append("X-Aurum-Lifecycle: {}".format(lifecycle))
    title = (record.get("title") or "").lower()
    for product, mark in PRODUCT_BANNERS:
        if re.search(r"\b(?:{})\b".format(product), title):
            if mark not in banner.lower():
                reasons.append("Server banner '{}' is not the claimed "
                               "{}".format(banner, mark))
            break
    if reasons:
        return result("refuted", "; ".join(reasons), target, "HEAD", status)
    return result("inconclusive", "banner '{}' only; no safe check can "
                  "confirm the claim".format(banner), target, "HEAD", status)


def verify(record, args, baselines):
    """Choose the safe live test that matches a finding's claim."""
    host = record["asset"]
    if host not in LIVE_TARGETS:
        return result("not_testable", "asset is outside the live "
                      "verification scope", None, None)
    location = record.get("location")
    if location and location != "/":
        if host not in baselines:
            resp, _ = fetch(host, BASELINE_PATH, "GET", args)
            baselines[host] = resp["body"] if resp else None
        return verify_resource(record, args, baselines[host])
    if record.get("port") in WEB_PORTS:
        return verify_host(record, args)
    return result("not_testable", "port {} has no safe HTTP check on the "
                  "lightweight copy".format(record.get("port")), None, None)


def resolve_input(path):
    """Find the input file, falling back to outputs/triaged.json."""
    for candidate in (path, os.path.join("outputs", path), DEFAULT_IN):
        if candidate and os.path.isfile(candidate):
            return candidate
    raise SystemExit("input not found: {}".format(path))


def main():
    """Verify the needs-verification findings and emit JSON."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", nargs="?", default=NEEDS_IN,
                        help="needs_verification.json or triaged.json")
    parser.add_argument("--target", help="only verify this asset")
    parser.add_argument("--port", type=int, default=LIVE_PORT)
    parser.add_argument("--timeout", type=float, default=TIMEOUT)
    args = parser.parse_args()
    records = load_json(resolve_input(args.input))
    baselines = {}
    checked = {}
    printed = []
    for record in records:
        if record.get("triage", "needs_verification") != \
                "needs_verification":
            continue
        if args.target and record["asset"] != args.target:
            continue
        outcome = verify(record, args, baselines)
        checked[record["merged_id"]] = outcome
        entry = {"merged_id": record["merged_id"]}
        entry.update(outcome)
        printed.append(entry)
    print(json.dumps(printed, indent=2))
    if os.path.isdir("outputs"):
        everything = load_json(DEFAULT_IN) \
            if os.path.isfile(DEFAULT_IN) else records
        full = []
        for record in everything:
            outcome = checked.get(record["merged_id"])
            if outcome is None:
                state = "not_required" \
                    if record.get("triage") != "needs_verification" \
                    else "not_run"
                outcome = result(state, None, None, None)
            entry = dict(record)
            entry["verification"] = {"merged_id": record["merged_id"],
                                     "verified": outcome["verified"],
                                     "evidence": outcome["evidence"],
                                     "target": outcome["target"]}
            full.append(entry)
        with open(OUT_FILE, "w") as handle:
            handle.write(json.dumps(full, indent=2) + "\n")


if __name__ == "__main__":
    main()
