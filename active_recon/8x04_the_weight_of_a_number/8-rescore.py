#!/usr/bin/python3
"""Re-score findings from CVSS base severity to environmental severity.

Reads the verified findings and the asset-criticality model, parses each
finding's CVSS vector (v3.1 or v4.0, detected from its prefix, never one
parsed as the other) and maps the asset it sits on to environmental
metrics: security requirements -> CR/IR/AR, network position and
lifecycle -> a modified attack vector and blast radius. Scoring itself
is done by the vetted reference/cvss_helper.py.
Base and environmental stay side by side. No exploitation state (CVSS
v3.1 temporal or v4.0 threat metrics) is ever written: v4.0 results
are CVSS-BE.

Note: in v4.0 CR/IR/AR default to High, so requirements can only lower
a score; a crown jewel climbs through its wider blast radius instead.

Usage: ./8-rescore.py [verified.json] [asset_model.json]
"""
import importlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "reference"))
cvss_helper = importlib.import_module("cvss_helper")

DEFAULT_IN = os.path.join("outputs", "verified.json")
DEFAULT_MODEL = os.path.join("context", "asset_model.json")
OUT_FILE = os.path.join("outputs", "rescored.json")
# Attack vectors from most to least remote
AV_ORDER = "NALP"
INTERNAL = {"internal-reachable"}
ISOLATED = {"isolated"}
OUT_OF_SERVICE = {"decommissioned", "retired"}
# Security requirement -> modified subsequent-system impact (blast radius)
SUBSEQUENT = {"H": "H", "M": "L", "L": "L"}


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


def asset_index(model):
    """Return the asset model entries keyed by canonical asset name."""
    return {entry["asset"]: entry for entry in model.get("assets", [])}


def vector_metrics(vector):
    """Split 'CVSS:x/AV:N/AC:L/...' into {'AV': 'N', 'AC': 'L', ...}."""
    metrics = {}
    for token in vector.split("/")[1:]:
        key, sep, value = token.partition(":")
        if sep:
            metrics[key] = value
    return metrics


def environment_for(vector, version, asset):
    """Map one asset of the criticality model to CVSS environmental metrics."""
    req = asset.get("security_requirements", {})
    mods = {"CR": req.get("C", "M"), "IR": req.get("I", "M"),
            "AR": req.get("A", "M")}
    metrics = vector_metrics(vector)
    position = asset.get("network_position")
    out_of_reach = position in ISOLATED or \
        asset.get("lifecycle") in OUT_OF_SERVICE
    crown_jewel = asset.get("criticality") == "critical"
    if out_of_reach:
        ceiling = "L"
    elif position in INTERNAL:
        ceiling = "A"
    else:
        ceiling = None
    attack_vector = metrics.get("AV", "N")
    if ceiling and AV_ORDER.index(ceiling) > AV_ORDER.index(attack_vector):
        mods["MAV"] = ceiling
    if out_of_reach:
        # Blast radius shrinks: nothing downstream trusts this host
        if version == "4.0":
            mods.update({"MSC": "N", "MSI": "N", "MSA": "N"})
        elif metrics.get("S") == "C":
            mods["MS"] = "U"
    elif crown_jewel:
        # Blast radius grows: the payment flow downstream trusts this host
        if version == "4.0":
            mods.update({"MSC": SUBSEQUENT[mods["CR"]],
                         "MSI": SUBSEQUENT[mods["IR"]],
                         "MSA": SUBSEQUENT[mods["AR"]]})
        elif metrics.get("S") == "U":
            mods["MS"] = "C"
    return mods


def rescore(record, assets):
    """Return base and environmental scores for one finding."""
    cvss = record.get("cvss") or {}
    vector = cvss.get("vector")
    scanner_base = cvss.get("base_score")
    entry = {
        "merged_id": record["merged_id"],
        "asset": record["asset"],
        "vector_version": None,
        "base": None,
        "environmental": None,
        "scanner_base": scanner_base,
        "delta": None,
        "divergence": None,
        "vector": vector,
        "environmental_vector": None,
        "environmental_metrics": None,
        "rescore_note": None,
    }
    if not vector:
        entry["rescore_note"] = "no CVSS vector reported; not scored"
        return entry
    version = cvss_helper.detect_version(vector)
    entry["vector_version"] = version
    entry["base"] = round(cvss_helper.base_score(vector), 1)
    asset = assets.get(record["asset"])
    if asset is None:
        entry["rescore_note"] = "asset not in the criticality model; " \
            "environmental not computed"
        return entry
    mods = environment_for(vector, version, asset)
    env_vector = cvss_helper.with_environment(vector, mods)
    environmental = round(cvss_helper.environmental_score(env_vector), 1)
    reference = scanner_base if scanner_base is not None else entry["base"]
    delta = round(environmental - reference, 1)
    entry.update({
        "environmental": environmental,
        "delta": delta,
        "divergence": abs(delta),
        "environmental_vector": env_vector,
        "environmental_metrics": mods,
    })
    return entry


def main():
    """Re-score every verified finding and emit JSON."""
    args = sys.argv[1:]
    source = find_file(args[0] if args else DEFAULT_IN, "outputs")
    model = find_file(args[1] if len(args) > 1 else DEFAULT_MODEL,
                      "context")
    assets = asset_index(load_json(model))
    full = []
    summary = []
    for record in load_json(source):
        scores = rescore(record, assets)
        merged = dict(record)
        merged.update(scores)
        full.append(merged)
        summary.append({k: scores[k] for k in (
            "merged_id", "asset", "vector_version", "base",
            "environmental", "delta")})
    print(json.dumps(summary, indent=2))
    if os.path.isdir("outputs"):
        with open(OUT_FILE, "w") as handle:
            handle.write(json.dumps(full, indent=2) + "\n")


if __name__ == "__main__":
    main()
