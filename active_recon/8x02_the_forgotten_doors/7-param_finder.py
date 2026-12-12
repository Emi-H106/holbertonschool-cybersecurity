#!/usr/bin/python3
"""Parameter finder: detect hidden parameters by the change they cause.

Usage: ./7-param_finder.py <endpoint_url> [wordlist]

An endpoint can behave like two endpoints depending on a parameter
nobody documented. This tool baselines the endpoint (and confirms that
junk parameters are ignored), fuzzes parameter NAMES with a harmless
value, and flags a name only when its response differs from both
baselines. It confirms; it never injects or leverages.
"""
import os
import statistics
import sys
import time
import uuid

import requests

USER_AGENT = "Ridgeline-Recon/1.0 (authorised enumeration)"
TIMEOUT = 8
PROBE_VALUE = "1"
LENGTH_MARGIN = 48
SLOW_FACTOR = 3.0
DEFAULT_WORDLIST = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "wordlists", "parameters-small.txt")


def send(session, url, params):
    """GET url with params; return (status, length, text, seconds) or None."""
    start = time.monotonic()
    try:
        resp = session.get(url, params=params, timeout=TIMEOUT,
                           allow_redirects=False)
    except requests.RequestException:
        return None
    elapsed = time.monotonic() - start
    return resp.status_code, len(resp.content), resp.text, elapsed


def baseline(session, url):
    """Model the endpoint with no parameter and with ignored junk ones."""
    samples = []
    plain = send(session, url, {})
    if plain is None:
        return None
    samples.append(plain)
    for _ in range(3):
        junk = {uuid.uuid4().hex[:10]: PROBE_VALUE}
        result = send(session, url, junk)
        if result is not None:
            samples.append(result)
    statuses = {s[0] for s in samples}
    lengths = [s[1] for s in samples]
    times = [s[3] for s in samples]
    return {
        "status": plain[0],
        "statuses": statuses,
        "length": statistics.median(lengths),
        "spread": max(lengths) - min(lengths),
        "time": statistics.median(times),
    }


def changed(base, status, length, seconds):
    """Return a reason string if the response differs, else ''."""
    if status not in base["statuses"]:
        return "status"
    if abs(length - base["length"]) > base["spread"] + LENGTH_MARGIN:
        return "length"
    if base["time"] > 0 and seconds > base["time"] * SLOW_FACTOR:
        return "timing"
    return ""


def classify(name):
    """Hint at why a honored parameter matters, without leveraging it."""
    auth = ("role", "admin", "is_admin", "debug", "access", "auth",
            "token", "user", "uid", "account", "privilege", "scope")
    inject = ("id", "q", "query", "search", "filter", "sort", "file",
              "path", "page", "order", "name", "email")
    low = name.lower()
    if any(word in low for word in auth):
        return "authorization-relevant"
    if any(word in low for word in inject):
        return "injectable-looking"
    return "honored"


def load_params(path):
    """Read parameter names, skipping blanks and comments."""
    names = []
    with open(path, encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            name = line.strip()
            if name and not name.startswith("#") and name not in names:
                names.append(name)
    return names


def main():
    """Entry point."""
    if len(sys.argv) not in (2, 3):
        print("Usage: {} <endpoint_url> [wordlist]".format(sys.argv[0]),
              file=sys.stderr)
        sys.exit(1)
    url = sys.argv[1]
    wordlist = sys.argv[2] if len(sys.argv) == 3 else DEFAULT_WORDLIST

    try:
        names = load_params(wordlist)
    except OSError as err:
        print("[-] cannot read wordlist: {}".format(err), file=sys.stderr)
        sys.exit(1)

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    base = baseline(session, url)
    if base is None:
        print("[-] cannot reach {}".format(url), file=sys.stderr)
        sys.exit(1)
    print("[*] baseline: {} len={}".format(
        base["status"], int(base["length"])))

    for name in names:
        result = send(session, url, {name: PROBE_VALUE})
        if result is None:
            continue
        status, length, _text, seconds = result
        reason = changed(base, status, length, seconds)
        if reason == "timing":
            # A single slow sample is jitter; re-measure before trusting it.
            again = send(session, url, {name: PROBE_VALUE})
            if again is None or changed(base, again[0], again[1],
                                        again[3]) != "timing":
                reason = ""
        if reason:
            print("[+] param {!r:<12} {} len={:<6} "
                  "(behavior change, {})".format(
                      name, status, length, classify(name)))


if __name__ == "__main__":
    main()
