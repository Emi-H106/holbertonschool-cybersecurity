#!/usr/bin/python3
"""JavaScript analyzer: extract the back end the front end forgot to hide.

Usage: ./4-js_recon.py <base_url>

Parses the HTML for scripts, reads the webpack runtime/manifest to learn
the lazy-chunk filenames, fetches every chunk, and extracts endpoints
across several patterns. Also flags secrets that shipped to the browser.
"""
import re
import sys
from urllib.parse import urljoin

import requests

USER_AGENT = "Ridgeline-Recon/1.0 (authorised enumeration)"
TIMEOUT = 8

# Endpoint patterns: absolute paths, fetch()/axios calls, templated routes.
ENDPOINT_PATTERNS = (
    re.compile(r"""["'`](/[a-zA-Z0-9_./-]*(?:api|internal|admin|v\d)"""
               r"""[a-zA-Z0-9_./-]*)["'`]"""),
    re.compile(r"""(?:fetch|axios(?:\.\w+)?)\(\s*"""
               r"""["'`]([^"'`]+)["'`]"""),
    re.compile(r"""["'`](/[a-zA-Z0-9_./-]*\$\{[^}]+\}"""
               r"""[a-zA-Z0-9_./-]*)["'`]"""),
)

# Secret patterns that should never ship to a browser.
SECRET_PATTERNS = (
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("google-api-key",
     re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    ("bearer-secret", re.compile(r"""['"]?(?:secret|token|apikey|api_key)"""
                                 r"""['"]?\s*[:=]\s*"""
                                 r"""['"]([A-Za-z0-9/_+-]{16,})"""
                                 r"""['"]""", re.I)),
)


def get(session, url):
    """Fetch a URL; return text or None on failure."""
    try:
        resp = session.get(url, timeout=TIMEOUT)
    except requests.RequestException:
        return None
    if resp.status_code != 200:
        return None
    return resp.text


def find_script_srcs(html, base):
    """Return absolute URLs of <script src=...> entries in the HTML."""
    srcs = []
    for src in re.findall(r"""<script[^>]+src=["']([^"']+)["']""", html, re.I):
        srcs.append(urljoin(base, src))
    return srcs


def find_chunk_names(js_text, base):
    """Read the webpack manifest to build lazy-chunk URLs.

    webpack maps chunk ids to filename fragments, e.g. {7:"a1b2",...}.
    We rebuild the real URLs so we never have to render a view to load
    a rarely-loaded chunk.
    """
    urls = set()
    base_dir = base.rsplit("/", 1)[0] + "/"

    # Direct references to .js files anywhere in the bundle.
    for name in re.findall(r"""["'`]([a-zA-Z0-9_./-]+\.js)["'`]""", js_text):
        urls.add(urljoin(base_dir, name))

    # webpack id->hash maps: {7:"a1b2c3",8:"d4e5f6"} with a filename template.
    tmpl = re.search(r'["\'`]\.?/?' + r'([a-zA-Z0-9_./-]*)'
                     r'"\s*\+\s*\{([^}]+)\}', js_text)
    maps = re.findall(r'(\d+):"([a-z0-9]+)"', js_text)
    if maps:
        for cid, h in maps:
            for ext in ("", ".chunk"):
                urls.add(urljoin(base_dir, "{}.{}{}.js".format(cid, h, ext)))
                urls.add(urljoin(base_dir, "{}.{}{}.js".format(h, cid, ext)))
    _ = tmpl
    return urls


def extract_endpoints(js_text):
    """Extract endpoints across multiple patterns."""
    found = set()
    for pattern in ENDPOINT_PATTERNS:
        for match in pattern.findall(js_text):
            route = match.strip()
            if route.startswith("/") and len(route) > 1:
                found.add(route)
    return found


def extract_secrets(js_text):
    """Extract keys/tokens that should never have shipped to a browser."""
    found = set()
    for label, pattern in SECRET_PATTERNS:
        for match in pattern.findall(js_text):
            found.add((label, match))
    return found


def main():
    """Entry point."""
    if len(sys.argv) != 2:
        print("Usage: {} <base_url>".format(sys.argv[0]), file=sys.stderr)
        sys.exit(1)
    base = sys.argv[1].rstrip("/")

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    html = get(session, base + "/")
    if html is None:
        print("[-] cannot reach {}".format(base), file=sys.stderr)
        sys.exit(1)

    assets = find_script_srcs(html, base + "/")
    chunks = set(assets)
    for url in assets:
        js_text = get(session, url)
        if js_text:
            chunks.update(find_chunk_names(js_text, url))

    endpoints = {}
    secrets = {}
    for url in sorted(chunks):
        js_text = get(session, url)
        if js_text is None:
            continue
        tag = url.rsplit("/", 1)[-1]
        for route in extract_endpoints(js_text):
            endpoints.setdefault(route, tag)
        for label, value in extract_secrets(js_text):
            secrets.setdefault(value, (label, tag))

    for route in sorted(endpoints):
        print("[+] endpoint  {:<32} (in {})".format(route, endpoints[route]))
    for value in sorted(secrets):
        label, tag = secrets[value]
        print("[+] key       {:<32} ({}, in {})".format(value, label, tag))


if __name__ == "__main__":
    main()
