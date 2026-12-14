#!/usr/bin/python3
"""Triage correlated findings on principled signals only.

Each merged finding from 4-correlate.py becomes trusted,
suspected_false_positive or needs_verification, with the signal that
decided it: cross-scanner contradiction, conflict with the asset model
or known coverage, and the low-confidence tags from normalization.
The needs_verification set is also written to needs_verification.json
for 7-verify.py.
"""
import json
import os
import sys

DEFAULT_IN = os.path.join("outputs", "correlated.json")
OUT_FILE = os.path.join("outputs", "triaged.json")
NEEDS_FILE = os.path.join("outputs", "needs_verification.json")
ASSET_MODEL = os.path.join("context", "asset_model.json")
SOURCE_ORDER = ("nikto", "openvas", "nessus")
SEVERITY_RANK = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
MEDIUM = SEVERITY_RANK["medium"]
# Below this a finding carries a low-confidence tag from normalization;
# at this value its own scanner gave no evidence either way.
LOW_CONFIDENCE = 0.5
HIGH_VALUE = {"critical", "high"}
OUT_OF_SERVICE = {"decommissioned", "retired"}
ISOLATED = {"isolated"}


def load_json(path):
    """Read a JSON file."""
    with open(path) as handle:
        return json.load(handle)


def asset_index(path):
    """Return the asset model entries keyed by canonical asset name."""
    if not os.path.isfile(path):
        return {}
    return {entry["asset"]: entry
            for entry in load_json(path).get("assets", [])}


def surface_coverage(records):
    """Map each asset:port surface to the scanners that reported on it."""
    coverage = {}
    for record in records:
        if record.get("port") is None:
            continue
        surface = (record["asset"], record["port"])
        coverage.setdefault(surface, set()).update(record["sources"])
    return coverage


def silent_scanners(record, coverage):
    """Scanners that examined the same surface but did not report this."""
    seen = coverage.get((record["asset"], record.get("port")), set())
    return [s for s in SOURCE_ORDER
            if s in seen and s not in record["sources"]]


def is_probeable(record):
    """True when the finding names a specific resource a GET can check."""
    location = record.get("location")
    return bool(location) and location != "/"


def triage(record, assets, silent):
    """Return (triage, signals) for one merged finding."""
    asset = assets.get(record["asset"])
    severity = SEVERITY_RANK[record["severity"]]
    confidence = record["confidence"]
    classification = record["classification"]
    if asset is None:
        return "needs_verification", ["unknown-asset"]
    if severity >= MEDIUM and (asset.get("lifecycle") in OUT_OF_SERVICE
                               or asset.get("network_position")
                               in ISOLATED):
        return "needs_verification", ["asset-model-conflict"]
    if classification == "agreed":
        return "trusted", ["multi-scanner-agreement"]
    if classification == "contested" and len(record["sources"]) > 1:
        return "needs_verification", ["severity-contradiction"]
    low = confidence < LOW_CONFIDENCE
    contradicted = classification == "contested" and silent \
        and confidence <= LOW_CONFIDENCE
    if low or contradicted:
        signals = []
        if contradicted:
            signals.append("cross-scanner-contradiction")
        if low:
            signals.append("low-confidence-check-class")
        if is_probeable(record) and asset.get("criticality") in HIGH_VALUE:
            return "needs_verification", \
                ["probeable-low-confidence-claim"] + signals
        return "suspected_false_positive", signals
    if classification == "contested":
        return "needs_verification", ["cross-scanner-silence"]
    if severity == 0:
        return "trusted", ["informational-observation"]
    if severity >= MEDIUM:
        if asset.get("criticality") == "critical":
            return "needs_verification", ["single-source-on-crown-jewel"]
        return "needs_verification", ["single-source-unchecked"]
    return "trusted", ["uncontradicted-low-impact"]


def triage_all(records, assets):
    """Triage every merged finding and keep its correlated fields."""
    coverage = surface_coverage(records)
    result = []
    for record in records:
        silent = silent_scanners(record, coverage)
        verdict, signals = triage(record, assets, silent)
        entry = {
            "merged_id": record["merged_id"],
            "triage": verdict,
            "signal": signals[0],
            "signals": signals,
            "contradicted_by": silent,
        }
        entry.update({k: v for k, v in record.items()
                      if k != "merged_id"})
        result.append(entry)
    return result


def main():
    """Read correlated findings, triage them and emit JSON."""
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_IN
    if not os.path.isfile(path) and \
            os.path.isfile(os.path.join("outputs", path)):
        path = os.path.join("outputs", path)
    triaged = triage_all(load_json(path), asset_index(ASSET_MODEL))
    output = json.dumps(triaged, indent=2)
    print(output)
    if os.path.isdir("outputs"):
        with open(OUT_FILE, "w") as handle:
            handle.write(output + "\n")
        pending = [t for t in triaged if t["triage"] == "needs_verification"]
        with open(NEEDS_FILE, "w") as handle:
            handle.write(json.dumps(pending, indent=2) + "\n")


if __name__ == "__main__":
    main()
