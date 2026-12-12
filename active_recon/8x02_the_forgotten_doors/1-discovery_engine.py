#!/usr/bin/python3
"""Content discovery engine that models soft-404 behaviour.

Usage: ./1-discovery_engine.py <base_url> [wordlist]

The engine first learns what "not found" looks like on the target by
requesting paths that cannot exist, then walks a wordlist and reports
only the responses that break that signature.
"""
import os
import re
import sys
import uuid
from collections import Counter

import requests

USER_AGENT = "Ridgeline-Recon/1.0 (authorised enumeration)"
TIMEOUT = 5
BASELINE_PROBES = 4
PROBE_SUFFIXES = ("", ".php", "/", ".html")
LENGTH_MARGIN = 32
DEFAULT_WORDLIST = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "wordlists", "content-small.txt")


def fetch(session, base, path):
    """Request base/path without following redirects.

    Returns (status, normalised_length, body_text) or None on failure.
    The path is stripped from the body before measuring, so pages that
    echo the requested path back do not change length per request.
    """
    url = "{}/{}".format(base, path)
    try:
        resp = session.get(url, timeout=TIMEOUT, allow_redirects=False)
    except requests.RequestException:
        return None
    body = resp.content.replace(path.encode(), b"")
    return resp.status_code, len(body), resp.text


def fingerprint(text):
    """Return a short, lower-case content fingerprint for a page."""
    match = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
    if match and match.group(1).strip():
        return " ".join(match.group(1).split()).lower()[:60]
    plain = re.sub(r"<[^>]+>", " ", text)
    for line in plain.splitlines():
        line = " ".join(line.split())
        if line:
            return line.lower()[:60]
    return ""


def impossible_paths():
    """Generate random uuid-based paths that cannot exist on the target."""
    for i in range(BASELINE_PROBES):
        suffix = PROBE_SUFFIXES[i % len(PROBE_SUFFIXES)]
        yield uuid.uuid4().hex + suffix


def baseline_not_found(session, base):
    """Request impossible paths and model the soft_404 response."""
    probes = []
    for path in impossible_paths():
        result = fetch(session, base, path)
        if result is None:
            return None
        probes.append(result)

    status = Counter(p[0] for p in probes).most_common(1)[0][0]
    lengths = sorted(p[1] for p in probes)
    fps = Counter(fingerprint(p[2]) for p in probes)
    fp, count = fps.most_common(1)[0]
    return {
        "status": status,
        "length": lengths[len(lengths) // 2],
        "spread": lengths[-1] - lengths[0],
        "fp": fp if count == len(probes) else "",
    }


def breaks_signature(soft_404, status, length, text):
    """True when a response differs from the soft_404 baseline."""
    if status != soft_404["status"]:
        return True
    margin = soft_404["spread"] + LENGTH_MARGIN
    if abs(length - soft_404["length"]) > margin:
        return True
    if soft_404["fp"] and soft_404["fp"] not in text.lower():
        return True
    return False


def load_wordlist(path):
    """Read candidate paths, skipping blanks and comments."""
    words = []
    with open(path, encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            word = line.strip().lstrip("/")
            if word and not word.startswith("#") and word not in words:
                words.append(word)
    return words


def main():
    """Entry point."""
    if len(sys.argv) not in (2, 3):
        print("Usage: {} <base_url> [wordlist]".format(sys.argv[0]),
              file=sys.stderr)
        sys.exit(1)
    base = sys.argv[1].rstrip("/")
    wordlist = sys.argv[2] if len(sys.argv) == 3 else DEFAULT_WORDLIST

    try:
        words = load_wordlist(wordlist)
    except OSError as err:
        print("[-] cannot read wordlist: {}".format(err), file=sys.stderr)
        sys.exit(1)

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    soft_404 = baseline_not_found(session, base)
    if soft_404 is None:
        print("[-] cannot reach {}".format(base), file=sys.stderr)
        sys.exit(1)
    print('[*] soft-404 signature: {} len={} fp="{}"'.format(
        soft_404["status"], soft_404["length"], soft_404["fp"]))

    failures = 0
    for word in words:
        result = fetch(session, base, word)
        if result is None:
            failures += 1
            continue
        status, length, text = result
        if breaks_signature(soft_404, status, length, text):
            print("[+] {:<16} {} len={:<5} (breaks signature)".format(
                "/" + word, status, length))
    if failures:
        print("[!] {} requests failed".format(failures), file=sys.stderr)


if __name__ == "__main__":
    main()
