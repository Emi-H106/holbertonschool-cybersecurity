#!/usr/bin/python3
"""Prioritize findings by business risk, not by base score.

Reads the re-scored findings and the threat context (CISA KEV
membership and EPSS probability), and produces the final action order
as JSON and as a CSV priority table.
Risk = environmental score x business-criticality weight
       + KEV bonus (exploited in the wild) + EPSS weight x probability.
The base score never enters the calculation: it is shown only so the
inversions against the base-score order stay visible.
Only findings agreed across scanners or confirmed by live verification
are reported; every other finding is listed with the reason it is not.

Usage: ./9-prioritize.py [rescored.json] [threat_context.json]
"""
import csv
import io
import json
import os
import sys

DEFAULT_IN = os.path.join("outputs", "rescored.json")
DEFAULT_THREAT = os.path.join("context", "threat_context.json")
ASSET_MODEL = os.path.join("context", "asset_model.json")
OUT_JSON = os.path.join("outputs", "priority.json")
OUT_CSV = os.path.join("outputs", "priority.csv")
# Business weight of an asset's role (the CDE is the crown jewel)
CRITICALITY_WEIGHT = {"critical": 1.5, "high": 1.0, "medium": 0.8,
                      "low": 0.5}
# Exploited in the wild is a fact: it outweighs a forecast
KEV_BONUS = 3.0
EPSS_WEIGHT = 2.0
PRIORITY_BANDS = ((12.0, "critical"), (8.0, "high"), (4.0, "medium"),
                  (0.0, "low"))
# Confirmed findings without any CVSS vector: priority from criticality
UNSCORED_PRIORITY = {"critical": "high", "high": "high",
                     "medium": "medium", "low": "low"}
PRIORITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3,
                  "not_reported": 4}
CSV_FIELDS = ("rank", "merged_id", "asset", "base", "environmental", "kev",
              "epss", "confidence", "verification", "priority",
              "justification")


def load_json(path):
    """Read a JSON file."""
    with open(path) as handle:
        return json.load(handle)


def find_file(path, folder):
    """Find a file as given or inside the expected folder."""
    for candidate in (path, os.path.join(folder, os.path.basename(path))):
        if os.path.isfile(candidate):
            return candidate
    raise SystemExit("file not found: {}".format(path))


def threat_for(record, by_cve):
    """Return (kev, epss) for a finding from all of its CVEs."""
    kev = False
    epss = None
    for cve in record.get("cve") or []:
        info = by_cve.get(cve)
        if not info:
            continue
        kev = kev or bool(info.get("kev"))
        if info.get("epss") is not None:
            epss = max(epss or 0.0, float(info["epss"]))
    return kev, epss


def verified_state(record):
    """Return the live verification verdict of a finding."""
    return (record.get("verification") or {}).get("verified")


def exclusion(record):
    """Return why a finding is not reported, or None if it is."""
    state = verified_state(record)
    if state == "refuted":
        return "refuted by live verification"
    if state == "confirmed":
        return None
    if record.get("triage") == "suspected_false_positive":
        return "suspected false positive ({})".format(record.get("signal"))
    if record.get("classification") == "agreed":
        return None
    return "single source, neither corroborated nor verified"


def risk_score(environmental, weight, kev, epss):
    """Environmental x business weight + threat context. Never the base."""
    if environmental is None:
        return None
    risk = environmental * weight
    if kev:
        risk += KEV_BONUS
    risk += EPSS_WEIGHT * (epss or 0.0)
    return round(risk, 2)


def band(risk):
    """Map a risk score to a priority label."""
    for threshold, label in PRIORITY_BANDS:
        if risk >= threshold:
            return label
    return "low"


def basis_of(record):
    """Say why a reported finding is trusted enough to report."""
    if verified_state(record) == "confirmed":
        return "confirmed by live verification"
    return "agreed by {}".format("+".join(record.get("sources") or []))


def justify(row, record):
    """Explain a position from environmental score and threat context."""
    threat = "KEV {}, EPSS {}".format(
        "listed (+{})".format(KEV_BONUS) if row["kev"] else "no",
        row["epss"] if row["epss"] is not None else "n/a")
    if row["excluded_reason"]:
        return "not reported: {}; env {}, {}".format(
            row["excluded_reason"], row["environmental"], threat)
    if row["risk"] is None:
        return "{}; no CVSS vector so no environmental score; priority " \
            "from {} asset criticality; {}".format(
                basis_of(record), row["criticality"], threat)
    text = "env {} x {} weight {} + {} = risk {}; {}".format(
        row["environmental"], row["criticality"], row["weight"], threat,
        row["risk"], basis_of(record))
    if row["outranks"]:
        text += "; outranks {} despite base {}".format(
            ", ".join(row["outranks"]), row["base"])
    return text


def prioritize(records, by_cve, assets):
    """Rank findings by business risk and record the inversions."""
    rows = []
    for record in records:
        asset = assets.get(record["asset"], {})
        criticality = asset.get("criticality", "medium")
        weight = CRITICALITY_WEIGHT.get(criticality, 1.0)
        kev, epss = threat_for(record, by_cve)
        environmental = record.get("environmental")
        risk = risk_score(environmental, weight, kev, epss)
        reason = exclusion(record)
        if reason:
            priority = "not_reported"
        elif risk is None:
            priority = UNSCORED_PRIORITY.get(criticality, "medium")
        else:
            priority = band(risk)
        base = record.get("scanner_base")
        if base is None:
            base = record.get("base")
        rows.append({
            "merged_id": record["merged_id"],
            "asset": record["asset"],
            "base": base,
            "environmental": environmental,
            "kev": kev,
            "epss": epss,
            "confidence": record.get("confidence"),
            "verification": verified_state(record),
            "priority": priority,
            "risk": risk,
            "criticality": criticality,
            "weight": weight,
            "excluded_reason": reason,
        })
    rows.sort(key=lambda r: (PRIORITY_ORDER[r["priority"]],
                             -(r["risk"] if r["risk"] is not None else -1),
                             r["merged_id"]))
    for rank, row in enumerate(rows, 1):
        row["rank"] = rank
        row["base_rank"] = None
    scored = sorted((r for r in rows if r["base"] is not None),
                    key=lambda r: (-r["base"], r["merged_id"]))
    for base_rank, row in enumerate(scored, 1):
        row["base_rank"] = base_rank
    by_id = {r["merged_id"]: r for r in records}
    for row in rows:
        row["outranks"] = []
        if row["priority"] != "not_reported" and row["base"] is not None:
            row["outranks"] = [o["merged_id"] for o in rows
                               if o["base"] is not None
                               and o["base"] > row["base"]
                               and o["rank"] > row["rank"]]
        row["justification"] = justify(row, by_id[row["merged_id"]])
    return rows


def to_csv(rows):
    """Render the priority table as CSV text."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_FIELDS)
    for row in rows:
        values = []
        for field in CSV_FIELDS:
            value = row[field]
            if isinstance(value, bool):
                value = "true" if value else "false"
            values.append("" if value is None else value)
        writer.writerow(values)
    return buffer.getvalue()


def main():
    """Prioritize the re-scored findings and emit JSON and CSV."""
    args = sys.argv[1:]
    source = find_file(args[0] if args else DEFAULT_IN, "outputs")
    threat = find_file(args[1] if len(args) > 1 else DEFAULT_THREAT,
                       "context")
    assets = {a["asset"]: a
              for a in load_json(ASSET_MODEL).get("assets", [])}
    by_cve = load_json(threat).get("by_cve", {})
    rows = prioritize(load_json(source), by_cve, assets)
    table = to_csv(rows)
    print(table, end="")
    if os.path.isdir("outputs"):
        with open(OUT_JSON, "w") as handle:
            handle.write(json.dumps(rows, indent=2) + "\n")
        with open(OUT_CSV, "w") as handle:
            handle.write(table)


if __name__ == "__main__":
    main()
