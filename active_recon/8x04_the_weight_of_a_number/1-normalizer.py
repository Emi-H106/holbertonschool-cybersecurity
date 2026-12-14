#!/usr/bin/python3
"""Normalize provided scanner reports into the Aurum Pay unified schema.

Task 1 parses Nikto, Task 2 adds OpenVAS, Task 3 adds Nessus.
The scanners are never run or wrapped: only their reports are read.
"""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

OUT_FILE = os.path.join("outputs", "normalized.json")
CVE_RE = re.compile(r"CVE-\d{4}-\d{4,7}", re.IGNORECASE)
IP_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
PATH_RE = re.compile(r"(?<![\w:/])/[A-Za-z][\w.\-/]*")

# Nikto check classes documented as noisy / false-positive prone
# (reference/SCANNER_FORMAT_NOTES.md)
NIKTO_NOISY_OSVDB = {"3092", "3093", "3233", "3268"}
NIKTO_CLASSES = (
    ("method", r"http methods|trace method|\bxst\b"),
    ("cookie", r"\bcookie\b"),
    ("etag", r"\betags?\b|\binode"),
    ("header", r"\bheader\b|x-powered-by"),
    ("banner", r"\boutdated\b"),
)
# check class -> (severity, confidence)
NIKTO_RATING = {
    "cve-specific": ("high", 0.85),
    "method": ("low", 0.20),
    "cookie": ("low", 0.20),
    "etag": ("info", 0.20),
    "header": ("info", 0.20),
    "banner": ("low", 0.40),
    "directory-guess": ("low", 0.30),
    "specific": ("medium", 0.85),
}

# OpenVAS: confidence comes from the scanner's own Quality of Detection.
# With no QoD reported there is no evidence either way: neutral value.
OPENVAS_NO_QOD_CONFIDENCE = 0.50

# Nessus: credentialed scan. Observed plugin output is evidence.
NESSUS_EVIDENCE_CONFIDENCE = 0.90
NESSUS_NO_EVIDENCE_CONFIDENCE = 0.60
# Nessus native 0-4 scale, used only when no CVSS score is reported
NESSUS_SEVERITY = {
    "0": "info", "1": "low", "2": "medium", "3": "high", "4": "critical",
}


def text_of(parent, tag):
    """Return the stripped text of a child element, or an empty string."""
    child = parent.find(tag)
    if child is None or child.text is None:
        return ""
    return child.text.strip()


def to_float(value):
    """Convert a value to float, or return None."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def map_severity(score):
    """Map a 0-10 score onto the schema scale (CVSS qualitative bands)."""
    if score is None or score <= 0:
        return "info"
    if score < 4.0:
        return "low"
    if score < 7.0:
        return "medium"
    if score < 9.0:
        return "high"
    return "critical"


def cvss_block(vector, score):
    """Build the schema cvss object for a v3.1 or v4.0 vector."""
    if not vector:
        return None
    for version in ("3.1", "4.0"):
        if vector.startswith("CVSS:{}/".format(version)):
            return {"version": version, "vector": vector,
                    "base_score": score}
    return None


def nikto_check_class(item, desc):
    """Return the Nikto check class of one item."""
    if CVE_RE.search(desc):
        return "cve-specific"
    if item.get("method", "").upper() in ("TRACE", "OPTIONS"):
        return "method"
    text = desc.lower()
    for name, pattern in NIKTO_CLASSES:
        if re.search(pattern, text):
            return name
    if item.get("osvdbid", "0") in NIKTO_NOISY_OSVDB:
        return "directory-guess"
    return "specific"


def parse_nikto(root):
    """Parse a Nikto XML report into unified findings."""
    findings = []
    count = 0
    for scan in root.iter("scandetails"):
        asset = (scan.get("targethostname") or scan.get("hostheader")
                 or scan.get("targetip") or "unknown")
        port = scan.get("targetport")
        port = int(port) if port and port.isdigit() else None
        site = scan.get("sitename", "")
        service = "https" if site.startswith("https") or port == 443 \
            else "http"
        for item in scan.iter("item"):
            count += 1
            desc = text_of(item, "description")
            osvdb = item.get("osvdbid", "0")
            check = nikto_check_class(item, desc)
            severity, confidence = NIKTO_RATING[check]
            link = text_of(item, "namelink")
            findings.append({
                "id": "F-NIK-{:03d}".format(count),
                "asset": asset,
                "asset_ip": scan.get("targetip"),
                "port": port,
                "protocol": "tcp",
                "service": service,
                "source": "nikto",
                "source_id": osvdb if osvdb != "0" else item.get("id"),
                "title": "nikto {} check".format(check),
                "description": desc,
                "severity": severity,
                "confidence": confidence,
                "cve": sorted({c.upper() for c in CVE_RE.findall(desc)}),
                "location": text_of(item, "uri") or None,
                "cvss": None,
                "references": [link] if link else [],
            })
    return findings


def parse_tags(text):
    """Split an OpenVAS 'key=value|key=value' tags string into a dict."""
    tags = {}
    for part in text.split("|"):
        key, sep, value = part.partition("=")
        if sep:
            tags[key.strip()] = value.strip()
    return tags


def split_port(text):
    """Split '443/tcp' into (443, 'tcp'); no number gives None."""
    number, _, proto = text.partition("/")
    port = int(number) if number.isdigit() else None
    return port, proto or None


def parse_openvas(root):
    """Parse an OpenVAS / GVM XML report into unified findings."""
    findings = []
    for count, result in enumerate(root.iter("result"), 1):
        nvt = result.find("nvt")
        if nvt is None:
            nvt = ET.Element("nvt")
        tags = parse_tags(text_of(nvt, "tags"))
        score = to_float(text_of(result, "severity"))
        if text_of(result, "threat").lower() == "log":
            severity = "info"
        else:
            severity = map_severity(score)
        qod = to_float(tags.get("qod"))
        confidence = round(qod / 100, 2) if qod is not None \
            else OPENVAS_NO_QOD_CONFIDENCE
        port, proto = split_port(text_of(result, "port"))
        name = text_of(result, "name") or text_of(nvt, "name")
        desc = text_of(result, "description") or name
        cves = {ref.get("id", "").upper() for ref in nvt.iter("ref")
                if ref.get("type", "").lower() == "cve"}
        cves.update(c.upper() for c in CVE_RE.findall(name + " " + desc))
        cves.discard("")
        digits = re.sub(r"\D", "", result.get("id", ""))
        number = int(digits) if digits else count
        host = text_of(result, "host") or "unknown"
        findings.append({
            "id": "F-OV-{:03d}".format(number),
            "asset": host,
            "asset_ip": host if IP_RE.match(host) else None,
            "port": port,
            "protocol": proto,
            "service": None,
            "source": "openvas",
            "source_id": nvt.get("oid"),
            "title": name,
            "description": desc,
            "severity": severity,
            "confidence": confidence,
            "cve": sorted(cves),
            "location": None,
            "cvss": cvss_block(tags.get("cvss_base_vector"),
                               to_float(text_of(nvt, "cvss_base"))),
            "references": [],
        })
    return findings


def host_tags(report_host):
    """Return the HostProperties tags of a Nessus ReportHost as a dict."""
    tags = {}
    props = report_host.find("HostProperties")
    if props is not None:
        for tag in props.iter("tag"):
            tags[tag.get("name")] = (tag.text or "").strip()
    return tags


def nessus_cvss(item):
    """Return (cvss block, base score), preferring v4.0 then v3.1."""
    v4 = text_of(item, "cvss4_vector")
    if v4:
        score = to_float(text_of(item, "cvss4_base_score"))
        if score is None:
            score = to_float(text_of(item, "cvss_base_score"))
        return cvss_block(v4, score), score
    v3 = text_of(item, "cvss3_vector")
    if v3:
        score = to_float(text_of(item, "cvss3_base_score"))
        return cvss_block(v3, score), score
    return None, to_float(text_of(item, "cvss_base_score"))


def parse_nessus(root):
    """Parse a .nessus (NessusClientData_v2) report into unified findings."""
    findings = []
    seen = set()
    for host in root.iter("ReportHost"):
        tags = host_tags(host)
        ip = tags.get("host-ip") or None
        asset = tags.get("host-fqdn") or host.get("name") or ip or "unknown"
        for item in host.iter("ReportItem"):
            block, score = nessus_cvss(item)
            if score is not None:
                severity = map_severity(score)
            else:
                severity = NESSUS_SEVERITY.get(item.get("severity", "0"),
                                               "info")
            output = text_of(item, "plugin_output")
            confidence = NESSUS_EVIDENCE_CONFIDENCE if output \
                else NESSUS_NO_EVIDENCE_CONFIDENCE
            name = item.get("pluginName", "")
            desc = text_of(item, "description") or name
            cves = {c.text.strip().upper() for c in item.iter("cve")
                    if c.text}
            cves.update(c.upper() for c in CVE_RE.findall(desc))
            plugin = item.get("pluginID", "")
            fid = "F-NES-{:03d}".format(int(plugin)) if plugin.isdigit() \
                else "F-NES-{}".format(plugin or "X")
            if fid in seen:
                fid = "{}-{}".format(fid, ip or asset)
            seen.add(fid)
            port = item.get("port", "")
            port = int(port) if port.isdigit() and port != "0" else None
            path = PATH_RE.search(output) or PATH_RE.search(desc)
            findings.append({
                "id": fid,
                "asset": asset,
                "asset_ip": ip,
                "port": port,
                "protocol": item.get("protocol") or None,
                "service": item.get("svc_name") or None,
                "source": "nessus",
                "source_id": plugin or None,
                "title": name or None,
                "description": desc,
                "severity": severity,
                "confidence": confidence,
                "cve": sorted(cves),
                "location": path.group(0) if path else None,
                "cvss": block,
                "references": text_of(item, "see_also").split(),
            })
    return findings


PARSERS = {
    "niktoscan": parse_nikto,
    "report": parse_openvas,
    "NessusClientData_v2": parse_nessus,
}


def parse_report(path):
    """Detect the report format from its root tag and parse it."""
    root = ET.parse(path).getroot()
    parser = PARSERS.get(root.tag)
    if parser is None:
        raise ValueError("unsupported report format: {}".format(root.tag))
    return parser(root)


def main():
    """Normalize every report given on the command line."""
    if len(sys.argv) < 2:
        print("Usage: {} <report> [report ...]".format(sys.argv[0]),
              file=sys.stderr)
        sys.exit(1)
    findings = []
    for path in sys.argv[1:]:
        findings.extend(parse_report(path))
    output = json.dumps(findings, indent=2)
    print(output)
    if os.path.isdir("outputs"):
        with open(OUT_FILE, "w") as handle:
            handle.write(output + "\n")


if __name__ == "__main__":
    main()
