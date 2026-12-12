#!/usr/bin/python3
"""Chain the layers end to end and confirm the misconfiguration is present.

Usage: ./9-chain.py

Each step feeds the next: find the admin virtual host by name, mine its
JavaScript for an internal endpoint, exercise that endpoint through the
API, apply the hidden parameter, and confirm the combination exposes a
missing-authorization misconfiguration. It stops at confirmation and
never exploits the finding.
"""
import os
import re
import sys
import uuid
from urllib.parse import urljoin

import requests

USER_AGENT = "Ridgeline-Recon/1.0 (authorised enumeration)"
TIMEOUT = 8
START = "http://driftwood.example"
DOMAIN = "driftwood.example"
VHOST_WORDLIST = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "wordlists", "vhosts-small.txt")
PARAM_WORDLIST = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "wordlists", "parameters-small.txt")

ENDPOINT_PATTERNS = (
    re.compile(r"""["'`](/[a-zA-Z0-9_./-]*(?:api|internal|admin|v\d)"""
               r"""[a-zA-Z0-9_./-]*)["'`]"""),
    re.compile(r"""(?:fetch|axios(?:\.\w+)?)\(\s*"""
               r"""["'`]([^"'`]+)["'`]"""),
)


def read_words(path):
    """Read a wordlist, skipping blanks and comments."""
    words = []
    try:
        with open(path, encoding="utf-8", errors="ignore") as handle:
            for line in handle:
                word = line.strip().strip("/")
                if word and not word.startswith("#") and word not in words:
                    words.append(word)
    except OSError:
        pass
    return words


def fetch_host(session, host, path="/"):
    """GET START/path while asking for a named vhost via the Host header."""
    try:
        resp = session.get(urljoin(START + "/", path),
                           headers={"Host": host},
                           timeout=TIMEOUT, allow_redirects=False)
    except requests.RequestException:
        return None
    return resp


def step_vhost(session):
    """Step 1: find the admin/dev virtual host by response differential."""
    probes = []
    for _ in range(3):
        probe = fetch_host(session, uuid.uuid4().hex + "." + DOMAIN)
        if probe is not None:
            probes.append(len(probe.content))
    default_len = sorted(probes)[len(probes) // 2] if probes else -1

    best = None
    for word in read_words(VHOST_WORDLIST):
        host = word if word.endswith(DOMAIN) else word + "." + DOMAIN
        resp = fetch_host(session, host)
        if resp is None:
            continue
        if abs(len(resp.content) - default_len) > 64:
            if "admin" in word or "dev" in word:
                return host
            if best is None:
                best = host
    return best


def step_js(session, host):
    """Step 2: mine the host's JS for an internal API endpoint."""
    resp = fetch_host(session, host)
    if resp is None:
        return None
    srcs = [urljoin(START + "/", s) for s in re.findall(
        r"""<script[^>]+src=["']([^"']+)["']""", resp.text, re.I)]
    chunks = set(srcs)
    for url in list(srcs):
        js = session_get(session, host, url)
        if js is None:
            continue
        base_dir = url.rsplit("/", 1)[0] + "/"
        for cid, h in re.findall(r'(\d+):"([a-z0-9]+)"', js):
            chunks.add(urljoin(base_dir, "{}.{}.js".format(cid, h)))
            chunks.add(urljoin(base_dir, "chunk.{}.{}.js".format(cid, h)))

    endpoints = set()
    for url in chunks:
        js = session_get(session, host, url)
        if js is None:
            continue
        for pattern in ENDPOINT_PATTERNS:
            for route in pattern.findall(js):
                if route.startswith("/api"):
                    endpoints.add(route.split("?")[0].rstrip("/"))
    internal = [e for e in endpoints if "internal" in e and "user" in e]
    if internal:
        return sorted(internal)[0]
    internal = sorted(e for e in endpoints if "internal" in e)
    return internal[0] if internal else (sorted(endpoints)[0]
                                         if endpoints else None)


def session_get(session, host, url):
    """GET an absolute url on host (Host header), returning text or None."""
    path = url.split(DOMAIN, 1)[-1] if DOMAIN in url else url
    resp = fetch_host(session, host, path or "/")
    if resp is None or resp.status_code != 200:
        return None
    return resp.text


def step_param(session, host, endpoint):
    """Step 3: apply the hidden parameter the endpoint honors."""
    base = fetch_host(session, host, endpoint)
    if base is None:
        return None, None, None
    base_len = len(base.content)
    for name in read_words(PARAM_WORDLIST):
        resp = fetch_host(session, host,
                          "{}?{}=1".format(endpoint, name))
        if resp is None:
            continue
        if abs(len(resp.content) - base_len) > 64:
            return name, base_len, len(resp.content)
    return None, base_len, None


def main():
    """Entry point."""
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    host = step_vhost(session)
    if not host:
        print("[-] chain broke: no admin vhost found", file=sys.stderr)
        sys.exit(1)
    print("[1] vhost  {}".format(host))

    endpoint = step_js(session, host)
    if not endpoint:
        print("[-] chain broke: no endpoint in JS", file=sys.stderr)
        sys.exit(1)
    print("[2] js     {}".format(endpoint))

    param, base_len, changed_len = step_param(session, host, endpoint)
    if not param:
        print("[-] chain broke: no honored parameter", file=sys.stderr)
        sys.exit(1)
    print("[3] param  {}".format(param))

    # Confirmation: the parameter changes the response without auth,
    # which proves the authorization check is missing. We do not exploit.
    print("[+] CONFIRMED: missing authorization on {!r} "
          "(present, not exploited)".format(param))
    print("    evidence: {} len {} -> {} when {!r} applied".format(
        endpoint, base_len, changed_len, param))


if __name__ == "__main__":
    main()
