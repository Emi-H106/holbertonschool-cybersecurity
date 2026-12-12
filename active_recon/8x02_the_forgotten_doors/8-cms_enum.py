#!/usr/bin/python3
"""CMS enumeration: pin versions and users, then reuse a vuln database.

Usage: ./8-cms_enum.py <base_url> [vuln_db.json]

The marketing/blog site runs a WordPress-like CMS. This tool drives the
enumeration (users, installed plugins and their EXACT versions) from
HTTP evidence itself, then cross-references a local vulnerability
database for the version-to-vulnerability lookup. The parsing, user
enumeration and version pinning are written here; only the vuln data is
reused. It confirms; it does not exploit.
"""
import json
import os
import re
import sys
from urllib.parse import urljoin

import requests

USER_AGENT = "Ridgeline-Recon/1.0 (authorised enumeration)"
TIMEOUT = 8
DEFAULT_DB = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "reference", "vulnerability_db.json")


def get(session, url):
    """GET a URL; return the response or None on failure."""
    try:
        return session.get(url, timeout=TIMEOUT, allow_redirects=False)
    except requests.RequestException:
        return None


def load_db(path):
    """Load the local vulnerability database (plugins -> version -> cves)."""
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def enum_users(session, base):
    """Enumerate CMS login names from the REST API and ?author redirects."""
    users = []

    resp = get(session, urljoin(base, "/wp-json/wp/v2/users"))
    if resp is not None and resp.status_code == 200:
        try:
            for entry in json.loads(resp.text):
                slug = entry.get("slug") or entry.get("name")
                if slug and slug not in users:
                    users.append(slug)
        except ValueError:
            pass

    for num in range(1, 6):
        probe = get(session, urljoin(base, "/?author={}".format(num)))
        if probe is None:
            continue
        location = probe.headers.get("Location", "")
        match = re.search(r"/author/([^/]+)/?", location)
        if match and match.group(1) not in users:
            users.append(match.group(1))
    return users


def pin_plugin_version(session, base, name):
    """Pin a plugin's EXACT version from its readme Stable tag."""
    for readme in ("readme.txt", "README.txt", "readme.md"):
        url = urljoin(base, "/wp-content/plugins/{}/{}".format(name, readme))
        resp = get(session, url)
        if resp is None or resp.status_code != 200:
            continue
        match = re.search(r"Stable tag:\s*([0-9][0-9A-Za-z.\-]*)",
                          resp.text, re.I)
        if match:
            return match.group(1).strip()
    return None


def detect_generator(session, base):
    """Read the generator meta tag for the core CMS version, if present."""
    resp = get(session, base)
    if resp is None or resp.status_code != 200:
        return None
    match = re.search(
        r'<meta[^>]+name=["\']generator["\'][^>]+'
        r'content=["\']([^"\']+)["\']', resp.text, re.I)
    return match.group(1).strip() if match else None


def confirm_plugins(session, base, db):
    """Confirm which database plugins are installed and pin each version."""
    installed = {}
    for name in db.get("plugins", {}):
        version = pin_plugin_version(session, base, name)
        if version:
            installed[name] = version
    return installed


def vulns_for(db, name, version):
    """Return the known vulnerabilities for a pinned plugin version."""
    return db.get("plugins", {}).get(name, {}).get(version, [])


def main():
    """Entry point."""
    if len(sys.argv) not in (2, 3):
        print("Usage: {} <base_url> [vuln_db.json]".format(sys.argv[0]),
              file=sys.stderr)
        sys.exit(1)
    base = sys.argv[1].rstrip("/") + "/"
    db_path = sys.argv[2] if len(sys.argv) == 3 else DEFAULT_DB

    try:
        db = load_db(db_path)
    except (OSError, ValueError) as err:
        print("[-] cannot load vuln db: {}".format(err), file=sys.stderr)
        sys.exit(1)

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    if get(session, base) is None:
        print("[-] cannot reach {}".format(base), file=sys.stderr)
        sys.exit(1)

    generator = detect_generator(session, base)
    if generator:
        print("[*] generator: {}".format(generator))

    for user in enum_users(session, base):
        print("[+] user    {}".format(user))

    installed = confirm_plugins(session, base, db)
    for name, version in sorted(installed.items()):
        print("[+] plugin  {} {}".format(name, version))
        for vuln in vulns_for(db, name, version):
            print("    known  {} {} ({})".format(
                vuln.get("id"), vuln.get("type"), vuln.get("severity")))


if __name__ == "__main__":
    main()
