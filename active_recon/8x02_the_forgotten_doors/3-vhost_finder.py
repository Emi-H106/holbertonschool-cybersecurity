#!/usr/bin/python3
"""Virtual host finder that classifies real hosts by response differential.

Usage: ./3-vhost_finder.py <domain> <ip> [wordlist]

The target IP serves several sites and picks one by the Host header.
Unknown names fall through to a catch-all default, so a 200 proves
nothing. This tool baselines the default response, then flags only the
names whose response differs from it.
"""
import os
import re
import sys
import uuid
from collections import Counter

import requests

USER_AGENT = "Ridgeline-Recon/1.0 (authorised enumeration)"
TIMEOUT = 5
BASELINE_PROBES = 3
LENGTH_MARGIN = 48
DEFAULT_WORDLIST = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "wordlists", "vhosts-small.txt")


def fetch(session, ip, host):
    """Request the IP while asking for a named virtual host.

    Returns (status, length, body_text) or None on failure.
    """
    try:
        resp = session.get("http://{}/".format(ip),
                           headers={"Host": host},
                           timeout=TIMEOUT, allow_redirects=False)
    except requests.RequestException:
        return None
    return resp.status_code, len(resp.content), resp.text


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


def baseline_default(session, ip, domain):
    """Model the catch-all default from the domain and unknown names."""
    probes = []
    hit = fetch(session, ip, domain)
    if hit is not None:
        probes.append(hit)
    for _ in range(BASELINE_PROBES):
        unknown = uuid.uuid4().hex + "." + domain
        result = fetch(session, ip, unknown)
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


def differs(baseline, status, length, text):
    """True when a vhost response differs from the catch-all default."""
    if status != baseline["status"]:
        return True
    if abs(length - baseline["length"]) > baseline["spread"] + LENGTH_MARGIN:
        return True
    if baseline["fp"] and baseline["fp"] not in text.lower():
        return True
    return False


def load_names(path, domain):
    """Build candidate host names from a wordlist of prefixes."""
    names = []
    with open(path, encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            word = line.strip().lower()
            if not word or word.startswith("#"):
                continue
            host = word if word.endswith(domain) else word + "." + domain
            if host not in names:
                names.append(host)
    return names


def main():
    """Entry point."""
    if len(sys.argv) not in (3, 4):
        print("Usage: {} <domain> <ip> [wordlist]".format(sys.argv[0]),
              file=sys.stderr)
        sys.exit(1)
    domain = sys.argv[1].strip().rstrip(".")
    ip = sys.argv[2].strip()
    wordlist = sys.argv[3] if len(sys.argv) == 4 else DEFAULT_WORDLIST

    try:
        names = load_names(wordlist, domain)
    except OSError as err:
        print("[-] cannot read wordlist: {}".format(err), file=sys.stderr)
        sys.exit(1)

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    baseline = baseline_default(session, ip, domain)
    if baseline is None:
        print("[-] cannot reach {}".format(ip), file=sys.stderr)
        sys.exit(1)
    print("[*] baseline: {} len={}".format(
        baseline["status"], baseline["length"]))

    for host in names:
        result = fetch(session, ip, host)
        if result is None:
            continue
        status, length, text = result
        if differs(baseline, status, length, text):
            print("[+] {:<32} {} len={:<5} (differs from baseline)".format(
                host, status, length))


if __name__ == "__main__":
    main()
