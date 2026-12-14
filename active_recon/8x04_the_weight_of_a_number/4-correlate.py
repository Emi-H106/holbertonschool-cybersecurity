#!/usr/bin/python3
"""Correlate normalized findings: merge one flaw reported by many scanners.

Reads the unified findings from 1-normalizer.py and merges those that
describe the same underlying vulnerability on the same asset, matching
on shared CVE or on the same service and flaw, never on titles alone.
Each merged finding is then classified as agreed, contested or unique,
and genuine single-scanner findings are flagged as coverage gaps.
"""
import json
import os
import re
import sys

DEFAULT_IN = os.path.join("outputs", "normalized.json")
OUT_FILE = os.path.join("outputs", "correlated.json")
ASSET_MODEL = os.path.join("context", "asset_model.json")
SOURCE_ORDER = ("nikto", "openvas", "nessus")
PREFERENCE = ("nessus", "openvas", "nikto")
SEVERITY_RANK = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
# Without a shared CVE, two findings are the same flaw only when their
# flaw wording overlaps at least this much on the same asset and port.
TEXT_MATCH_THRESHOLD = 0.6
STOPWORDS = {"the", "and", "for", "not", "with", "from", "this", "that",
             "remote", "host", "server", "service", "detected", "found"}
# Scanners that report one flaw but rate it this many levels apart
# contradict each other.
CONTRADICTION_GAP = 2
# A coverage gap is a unique finding that is a real vulnerability with
# strong evidence from its own scanner, on an asset the others scanned.
GAP_MIN_SEVERITY = "medium"
GAP_MIN_CONFIDENCE = 0.85


def load_json(path):
    """Read a JSON file."""
    with open(path) as handle:
        return json.load(handle)


def asset_aliases(path):
    """Map every hostname and IP in the asset model to one canonical name."""
    aliases = {}
    if not os.path.isfile(path):
        return aliases
    for entry in load_json(path).get("assets", []):
        name = entry.get("asset")
        for alias in (name, entry.get("ip")):
            if alias:
                aliases[alias.lower()] = name
    return aliases


def canonical_asset(finding, aliases):
    """Return the asset-model name of a finding's asset."""
    for key in (finding.get("asset"), finding.get("asset_ip")):
        if key and key.lower() in aliases:
            return aliases[key.lower()]
    return finding.get("asset") or "unknown"


def flaw_tokens(finding):
    """Return the meaningful words that name a finding's flaw."""
    text = finding.get("title") or ""
    if finding["source"] == "nikto" or not text:
        text = finding.get("description", "")
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if len(w) > 2 and w not in STOPWORDS}


def same_flaw(a, b):
    """Decide whether two findings describe one underlying vulnerability."""
    if a["source"] == b["source"] or a["_asset"] != b["_asset"]:
        return False
    cve_a = set(a.get("cve") or [])
    cve_b = set(b.get("cve") or [])
    if cve_a and cve_b:
        return bool(cve_a & cve_b)
    if a.get("port") != b.get("port"):
        return False
    tok_a, tok_b = a["_tokens"], b["_tokens"]
    if not tok_a or not tok_b:
        return False
    overlap = len(tok_a & tok_b) / min(len(tok_a), len(tok_b))
    return overlap >= TEXT_MATCH_THRESHOLD


def group_findings(findings):
    """Group findings that describe the same flaw (one per source)."""
    parent = list(range(len(findings)))
    sources = [{f["source"]} for f in findings]

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(findings)):
        for j in range(i + 1, len(findings)):
            if not same_flaw(findings[i], findings[j]):
                continue
            root_i, root_j = find(i), find(j)
            if root_i == root_j or sources[root_i] & sources[root_j]:
                continue
            parent[root_j] = root_i
            sources[root_i] |= sources[root_j]
    groups = {}
    for i, finding in enumerate(findings):
        groups.setdefault(find(i), []).append(finding)
    return list(groups.values())


def first(members, key):
    """Return the first non-null value of a key among members."""
    for member in members:
        if member.get(key) is not None:
            return member[key]
    return None


def best_cvss(members):
    """Return a member's CVSS block, preferring v4.0 then v3.1."""
    for version in ("4.0", "3.1"):
        for member in members:
            cvss = member.get("cvss")
            if cvss and cvss.get("version") == version:
                return cvss
    return None


def combined_confidence(members):
    """Independent agreeing sources raise confidence (noisy-OR)."""
    all_wrong = 1.0
    for member in members:
        all_wrong *= 1 - member["confidence"]
    return round(1 - all_wrong, 3)


def merge(group):
    """Build one merged finding from a group of source findings."""
    members = sorted(group, key=lambda f: PREFERENCE.index(f["source"]))
    title = next((m["title"] for m in members
                  if m.get("title") and m["source"] != "nikto"),
                 members[0].get("description"))
    rated = {m["source"]: m["severity"] for m in members}
    return {
        "asset": members[0]["_asset"],
        "asset_ip": first(members, "asset_ip"),
        "port": first(members, "port"),
        "service": first(members, "service"),
        "cve": sorted({c for m in members for c in m.get("cve") or []}),
        "sources": [s for s in SOURCE_ORDER if s in rated],
        "source_severity": {s: rated[s] for s in SOURCE_ORDER
                            if s in rated},
        "members": sorted(m["id"] for m in members),
        "title": title,
        "severity": max(rated.values(), key=SEVERITY_RANK.get),
        "confidence": combined_confidence(members),
        "cvss": best_cvss(members),
        "location": first(members, "location"),
    }


def scanner_coverage(findings):
    """Record which assets and asset:port surfaces each scanner examined."""
    coverage = {}
    for finding in findings:
        seen = coverage.setdefault(finding["source"],
                                   {"assets": set(), "surfaces": set()})
        seen["assets"].add(finding["_asset"])
        if finding.get("port") is not None:
            seen["surfaces"].add((finding["_asset"], finding["port"]))
    return coverage


def classify(record, coverage):
    """Return agreed, contested or unique for one merged finding."""
    if len(record["sources"]) > 1:
        ranks = [SEVERITY_RANK[s] for s in record["source_severity"].values()]
        if max(ranks) - min(ranks) >= CONTRADICTION_GAP:
            return "contested"
        return "agreed"
    if record["severity"] == "info" or record["port"] is None:
        return "unique"
    surface = (record["asset"], record["port"])
    for source, seen in coverage.items():
        if source not in record["sources"] and surface in seen["surfaces"]:
            return "contested"
    return "unique"


def is_coverage_gap(record, classification, coverage):
    """A genuine unique finding the other scanners should have caught."""
    if classification != "unique":
        return False
    if SEVERITY_RANK[record["severity"]] < SEVERITY_RANK[GAP_MIN_SEVERITY]:
        return False
    if record["confidence"] < GAP_MIN_CONFIDENCE:
        return False
    return any(record["asset"] in seen["assets"]
               for source, seen in coverage.items()
               if source not in record["sources"])


def correlate(findings, aliases):
    """Merge, classify and give each merged flaw a stable id."""
    for finding in findings:
        finding["_asset"] = canonical_asset(finding, aliases)
        finding["_tokens"] = flaw_tokens(finding)
    coverage = scanner_coverage(findings)
    merged = [merge(group) for group in group_findings(findings)]
    merged.sort(key=lambda m: (m["asset"], m["port"] or 0,
                               m["members"][0]))
    result = []
    for number, record in enumerate(merged, 1):
        classification = classify(record, coverage)
        entry = {
            "merged_id": "V-{:04d}".format(number),
            "classification": classification,
            "coverage_gap": is_coverage_gap(record, classification,
                                            coverage),
        }
        entry.update(record)
        result.append(entry)
    return result


def main():
    """Read normalized findings, correlate them and emit JSON."""
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_IN
    if not os.path.isfile(path) and \
            os.path.isfile(os.path.join("outputs", path)):
        path = os.path.join("outputs", path)
    merged = correlate(load_json(path), asset_aliases(ASSET_MODEL))
    output = json.dumps(merged, indent=2)
    print(output)
    if os.path.isdir("outputs"):
        with open(OUT_FILE, "w") as handle:
            handle.write(output + "\n")


if __name__ == "__main__":
    main()
