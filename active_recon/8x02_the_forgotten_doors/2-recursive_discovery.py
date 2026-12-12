#!/usr/bin/python3
"""Recursive content discovery that reasons about file extensions.

Usage: ./2-recursive_discovery.py <base_url> [wordlist]

Builds on the soft-404 baseline of Task 1: it descends into every
confirmed directory, rebuilds the not-found baseline at each level,
and only tries file extensions that the responses reveal.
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
MAX_DEPTH = 3
DEFAULT_WORDLIST = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "wordlists", "content-small.txt")


def fetch(session, base, path):
    """Request base/path without following redirects.

    Returns (status, normalised_length, body_text, headers) or None.
    """
    url = "{}/{}".format(base, path)
    try:
        resp = session.get(url, timeout=TIMEOUT, allow_redirects=False)
    except requests.RequestException:
        return None
    body = resp.content.replace(path.encode(), b"")
    return resp.status_code, len(body), resp.text, resp.headers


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


def impossible_paths(prefix):
    """Yield random uuid-based paths under prefix that cannot exist."""
    for i in range(BASELINE_PROBES):
        suffix = PROBE_SUFFIXES[i % len(PROBE_SUFFIXES)]
        yield prefix + uuid.uuid4().hex + suffix


def baseline_not_found(session, base, prefix):
    """Model the soft_404 response at one directory level."""
    probes = []
    for path in impossible_paths(prefix):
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


# Map an observed technology signature to the extensions it implies,
# instead of one universal blind list tried against every server.
TECH_EXTENSIONS = {
    "php": (".php", ".phps"),
    "asp": (".aspx", ".asp"),
    "jsp": (".jsp",),
    "python": (".py",),
    "node": (".js",),
}
# Extensions always worth a look (leaked backups, notes, static pages).
GENERIC_EXTENSIONS = (".bak", ".txt", ".html")


def detect_technologies(headers, text):
    """Return the technology keys visible in the response."""
    stack = " ".join([
        headers.get("Server", ""),
        headers.get("X-Powered-By", ""),
        headers.get("Set-Cookie", ""),
    ]).lower()
    found = set()
    if "php" in stack or ".php" in text.lower() or "phpsessid" in stack:
        found.add("php")
    if "asp" in stack or ".aspx" in text.lower():
        found.add("asp")
    if "jsp" in stack or "jsessionid" in stack:
        found.add("jsp")
    if "python" in stack or "werkzeug" in stack or "django" in stack:
        found.add("python")
    if "express" in stack or "node" in stack:
        found.add("node")
    return found


def infer_extensions(headers, text):
    """Map observed technology to extensions via the tech_extensions dict."""
    tech_extensions = dict(TECH_EXTENSIONS)
    extension_map = set()
    for tech in detect_technologies(headers, text):
        extension_map.update(tech_extensions[tech])
    extension_map.update(GENERIC_EXTENSIONS)
    return sorted(extension_map)


def looks_like_dir(status, headers, word):
    """True when a confirmed hit is a directory to recurse into."""
    if "." in word:
        return False
    location = headers.get("Location", "")
    if status in (301, 302) and location.rstrip("/").endswith(word):
        return True
    return status == 200


def load_wordlist(path):
    """Read candidate words, skipping blanks and comments."""
    words = []
    with open(path, encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            word = line.strip().lstrip("/")
            if word and not word.startswith("#") and word not in words:
                words.append(word)
    return words


def scan(session, base, words, prefix, depth, seen):
    """Scan one directory level, then recurse into found directories."""
    if depth > MAX_DEPTH or prefix in seen:
        return
    seen.add(prefix)
    soft_404 = baseline_not_found(session, base, prefix)
    if soft_404 is None:
        return

    subdirs = []
    for word in words:
        candidates = [word] + [word + e for e in infer_ext_cache(session)]
        for cand in candidates:
            result = fetch(session, base, prefix + cand)
            if result is None:
                continue
            status, length, text, headers = result
            if not breaks_signature(soft_404, status, length, text):
                continue
            path = "/" + prefix + cand
            if looks_like_dir(status, headers, cand):
                print("[+] {}/".format(path))
                subdirs.append(prefix + cand + "/")
            else:
                print("[+] {:<32} {} len={}".format(path, status, length))
            break

    for sub in subdirs:
        scan(session, base, words, sub, depth + 1, seen)


_EXT_CACHE = {}


def infer_ext_cache(session):
    """Return the extension list inferred once from the root response."""
    return _EXT_CACHE.get("exts", [""])


def prime_extensions(session, base):
    """Hit the root once to infer which extensions are worth trying."""
    result = fetch(session, base, "")
    if result is None:
        _EXT_CACHE["exts"] = [""]
        return
    _, _, text, headers = result
    _EXT_CACHE["exts"] = [""] + infer_extensions(headers, text)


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

    prime_extensions(session, base)
    scan(session, base, words, "", 0, set())


if __name__ == "__main__":
    main()
    