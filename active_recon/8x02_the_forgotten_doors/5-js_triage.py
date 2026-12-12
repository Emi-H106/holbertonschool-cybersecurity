#!/usr/bin/python3
"""Triage JavaScript references: live internal surface vs fossils and noise.

Usage: ./5-js_triage.py <base_url>

Builds on Task 4's extraction. It separates internal Driftwood
references from external noise (CDNs, analytics), probes each internal
candidate for liveness, treats a 410 as a fossil, and ranks the live
internal findings at the top.
"""
import re
import sys
from urllib.parse import urljoin, urlparse

import requests

USER_AGENT = "Ridgeline-Recon/1.0 (authorised enumeration)"
TIMEOUT = 8

ENDPOINT_PATTERNS = (
    re.compile(r"""["'`](/[a-zA-Z0-9_./-]*(?:api|internal|admin|v\d)"""
               r"""[a-zA-Z0-9_./-]*)["'`]"""),
    re.compile(r"""(?:fetch|axios(?:\.\w+)?)\(\s*"""
               r"""["'`]([^"'`]+)["'`]"""),
)
# Absolute URLs and bare hostnames mentioned in the bundles.
URL_PATTERN = re.compile(r"""https?://([a-zA-Z0-9.-]+\.[a-zA-Z]{2,})""")
HOST_PATTERN = re.compile(r"""["'`]([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+)["'`]""")


def get(session, url):
    """Fetch a URL; return text or None on failure."""
    try:
        resp = session.get(url, timeout=TIMEOUT)
    except requests.RequestException:
        return None
    if resp.status_code != 200:
        return None
    return resp.text


def collect_js(session, base):
    """Fetch the HTML, its scripts and their lazy chunks; return texts."""
    texts = []
    html = get(session, base + "/")
    if html is None:
        return texts
    srcs = [urljoin(base + "/", s) for s in
            re.findall(r"""<script[^>]+src=["']([^"']+)["']""", html, re.I)]
    chunks = set(srcs)
    for url in srcs:
        js_text = get(session, url)
        if not js_text:
            continue
        texts.append(js_text)
        base_dir = url.rsplit("/", 1)[0] + "/"
        for name in re.findall(r"""["'`]([a-zA-Z0-9_./-]+\.js)["'`]""",
                               js_text):
            chunks.add(urljoin(base_dir, name))
        for cid, h in re.findall(r'(\d+):"([a-z0-9]+)"', js_text):
            chunks.add(urljoin(base_dir, "{}.{}.js".format(cid, h)))
            chunks.add(urljoin(base_dir, "chunk.{}.{}.js".format(cid, h)))
    for url in chunks:
        if url not in srcs:
            js_text = get(session, url)
            if js_text:
                texts.append(js_text)
    return texts


def extract_references(texts):
    """Return (paths, hosts) found across all JavaScript texts."""
    paths, hosts = set(), set()
    for text in texts:
        for pattern in ENDPOINT_PATTERNS:
            for route in pattern.findall(text):
                route = route.strip()
                if route.startswith("/") and len(route) > 1:
                    paths.add(route)
        for host in URL_PATTERN.findall(text):
            hosts.add(host.lower())
        for host in HOST_PATTERN.findall(text):
            if "." in host and not host.endswith((".js", ".css", ".png")):
                hosts.add(host.lower())
    return paths, hosts


def is_internal(host, domain):
    """True when a hostname belongs to the Driftwood estate."""
    return host == domain or host.endswith("." + domain)


def probe(session, url):
    """Return the status code for a HEAD/GET probe, or None on failure."""
    try:
        resp = session.get(url, timeout=TIMEOUT, allow_redirects=False)
    except requests.RequestException:
        return None
    return resp.status_code


def main():
    """Entry point."""
    if len(sys.argv) != 2:
        print("Usage: {} <base_url>".format(sys.argv[0]), file=sys.stderr)
        sys.exit(1)
    base = sys.argv[1].rstrip("/")
    domain = urlparse(base).hostname
    parts = domain.split(".")
    root = ".".join(parts[-2:]) if len(parts) >= 2 else domain

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    texts = collect_js(session, base)
    if not texts:
        print("[-] no JavaScript retrieved from {}".format(base),
              file=sys.stderr)
        sys.exit(1)
    paths, hosts = extract_references(texts)

    internal_hosts = sorted(h for h in hosts if is_internal(h, root))
    external_hosts = sorted(h for h in hosts if not is_internal(h, root))

    live, fossils = [], []
    for host in internal_hosts:
        status = probe(session, "http://{}/".format(host))
        if status == 410:
            fossils.append(("host", host, status))
        elif status is not None:
            live.append(("host", host, status))
    for path in sorted(paths):
        status = probe(session, base + path)
        if status == 410:
            fossils.append(("path", path, status))
        elif status is not None and status < 400:
            live.append(("path", path, status))

    for kind, ref, status in live:
        print("[live]  {}".format(ref))
    for kind, ref, status in fossils:
        print("[dead]  {:<28} {} gone".format(ref, status))
    for host in external_hosts:
        print("[noise] {} (external)".format(host))


if __name__ == "__main__":
    main()
