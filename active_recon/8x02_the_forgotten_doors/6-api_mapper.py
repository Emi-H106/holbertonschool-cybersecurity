#!/usr/bin/python3
"""API mapper: infer undocumented endpoints, methods and structure.

Usage: ./6-api_mapper.py <api_base_url> [wordlist]

The JavaScript named a few routes; the API around them has no floor
plan. This tool learns the naming shape from the routes the front end
revealed, enumerates sibling routes, discovers which methods each route
honors, and reads response bodies for routes that were never named.
"""
import json
import os
import re
import sys
import uuid
from urllib.parse import urljoin, urlparse

import requests

USER_AGENT = "Ridgeline-Recon/1.0 (authorised enumeration)"
TIMEOUT = 8
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
DEFAULT_WORDLIST = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "wordlists", "content-small.txt")

ENDPOINT_PATTERNS = (
    re.compile(r"""["'`](/[a-zA-Z0-9_./-]*(?:api|internal|admin|v\d)"""
               r"""[a-zA-Z0-9_./-]*)["'`]"""),
    re.compile(r"""(?:fetch|axios(?:\.\w+)?)\(\s*"""
               r"""["'`]([^"'`]+)["'`]"""),
)
# Route-shaped strings inside JSON responses (structure hints).
JSON_ROUTE = re.compile(r"""(/api/[a-zA-Z0-9_./-]+)""")


def get(session, url):
    """GET a URL; return the response or None on failure."""
    try:
        return session.get(url, timeout=TIMEOUT, allow_redirects=False)
    except requests.RequestException:
        return None


def collect_js_endpoints(session, origin):
    """Fetch the site's JS and return the set of routes it names."""
    routes = set()
    resp = get(session, origin + "/")
    if resp is None or resp.status_code != 200:
        return routes
    srcs = [urljoin(origin + "/", s) for s in re.findall(
        r"""<script[^>]+src=["']([^"']+)["']""", resp.text, re.I)]
    chunks = set(srcs)
    for url in srcs:
        js = get(session, url)
        if js is None or js.status_code != 200:
            continue
        base_dir = url.rsplit("/", 1)[0] + "/"
        for cid, h in re.findall(r'(\d+):"([a-z0-9]+)"', js.text):
            chunks.add(urljoin(base_dir, "{}.{}.js".format(cid, h)))
            chunks.add(urljoin(base_dir, "chunk.{}.{}.js".format(cid, h)))
    for url in chunks:
        js = get(session, url)
        if js is None or js.status_code != 200:
            continue
        for pattern in ENDPOINT_PATTERNS:
            for route in pattern.findall(js.text):
                if route.startswith("/"):
                    routes.add(route.split("?")[0].rstrip("/"))
    return routes


def soft_404_length(session, parent):
    """Median body length for impossible children of a parent route."""
    lengths = []
    for _ in range(3):
        resp = get(session, parent + "/" + uuid.uuid4().hex)
        if resp is not None:
            lengths.append((resp.status_code, len(resp.content)))
    return lengths


def is_real(baseline, status, length):
    """True when (status, length) breaks the not-found baseline."""
    if not baseline:
        return status < 400
    statuses = {s for s, _ in baseline}
    lengths = [n for _, n in baseline]
    median = sorted(lengths)[len(lengths) // 2]
    if status not in statuses:
        return status < 400 or status in (401, 403, 405)
    return abs(length - median) > 48


def methods_for(session, url):
    """Return the HTTP methods a route honors (not 404/405)."""
    honored = []
    resp = get(session, url)
    allow = ""
    try:
        opt = session.options(url, timeout=TIMEOUT, allow_redirects=False)
        allow = opt.headers.get("Allow", "")
    except requests.RequestException:
        allow = ""
    for method in METHODS:
        if allow and method in allow:
            honored.append(method)
            continue
        try:
            r = session.request(
                method, url, timeout=TIMEOUT, allow_redirects=False)
        except requests.RequestException:
            continue
        if r.status_code not in (404, 405, 501):
            honored.append(method)
    _ = resp
    return honored


def routes_from_body(resp):
    """Extract route hints named inside a JSON response body."""
    hints = set()
    if resp is None:
        return hints
    ctype = resp.headers.get("Content-Type", "")
    if "json" not in ctype.lower():
        return hints
    try:
        data = json.loads(resp.text)
    except ValueError:
        data = None
    if data is not None:
        for hit in JSON_ROUTE.findall(json.dumps(data)):
            hints.add(hit.rstrip("/"))
    return hints


def load_words(path):
    """Read wordlist tokens, skipping blanks and comments."""
    words = []
    with open(path, encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            word = line.strip().strip("/")
            if word and not word.startswith("#") and word not in words:
                words.append(word)
    return words


def main():
    """Entry point."""
    if len(sys.argv) not in (2, 3):
        print("Usage: {} <api_base_url> [wordlist]".format(sys.argv[0]),
              file=sys.stderr)
        sys.exit(1)
    api_base = sys.argv[1].rstrip("/")
    wordlist = sys.argv[2] if len(sys.argv) == 3 else DEFAULT_WORDLIST
    parsed = urlparse(api_base)
    origin = "{}://{}".format(parsed.scheme, parsed.netloc)
    base_path = parsed.path.rstrip("/")

    try:
        words = load_words(wordlist)
    except OSError as err:
        print("[-] cannot read wordlist: {}".format(err), file=sys.stderr)
        sys.exit(1)

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    documented = {r for r in collect_js_endpoints(session, origin)
                  if r.startswith(base_path)}

    # Learn the naming shape: the parent folders the known routes sit in.
    parents = {r.rsplit("/", 1)[0] for r in documented} or {base_path}

    confirmed = {}
    for parent in sorted(parents):
        baseline = soft_404_length(session, origin + parent)
        for word in words:
            route = "{}/{}".format(parent, word)
            resp = get(session, origin + route)
            if resp is None:
                continue
            if is_real(baseline, resp.status_code, len(resp.content)):
                confirmed[route] = resp

    # Structure: routes named inside the bodies we just read.
    extra = [get(session, origin + r) for r in documented]
    for resp in list(confirmed.values()) + extra:
        for hint in routes_from_body(resp):
            if hint not in confirmed:
                probe = get(session, origin + hint)
                if probe is not None and probe.status_code < 400:
                    confirmed[hint] = probe

    all_routes = sorted(set(confirmed) | documented)
    for route in all_routes:
        honored = methods_for(session, origin + route)
        label = "" if route in documented else "   (undocumented)"
        methods = ", ".join(honored) if honored else "-"
        print("[+] {:<30} {}{}".format(route, methods, label))


if __name__ == "__main__":
    main()
