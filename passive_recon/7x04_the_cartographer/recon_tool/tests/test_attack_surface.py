#!/usr/bin/python3
"""Tests for the attack surface output generator."""

import json
from copy import deepcopy
from tempfile import TemporaryDirectory

from jsonschema import validate

from core.state import State
from core.correlation import CorrelationEngine
from output.attack_surface import AttackSurfaceGenerator


DOMAIN = "cartograph.example"
PORTAL = "portal.cartograph.example"
ADMIN = "admin.cartograph.example"


ATTACK_SURFACE_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "type": "object",
    "required": ["run", "assets"],
    "properties": {
        "run": {
            "type": "object",
            "required": [
                "authorized_domain",
                "modules_executed",
                "generated_at"
            ],
            "properties": {
                "authorized_domain": {
                    "type": "string"
                },
                "modules_executed": {
                    "type": "array",
                    "items": {"type": "string"}
                },
                "generated_at": {
                    "type": "string"
                },
                "failed_modules": {
                    "type": "array"
                },
                "blocked_out_of_scope": {
                    "type": "array"
                }
            }
        },
        "assets": {
            "type": "array",
            "items": {
                "type": "object",
                "required": [
                    "id",
                    "hostnames",
                    "ips",
                    "scope_status"
                ],
                "properties": {
                    "id": {
                        "type": "string"
                    },
                    "hostnames": {
                        "type": "array",
                        "items": {"type": "string"}
                    },
                    "ips": {
                        "type": "array",
                        "items": {"type": "string"}
                    },
                    "scope_status": {
                        "type": "string"
                    },
                    "ports": {
                        "type": "array"
                    },
                    "services": {
                        "type": "array"
                    },
                    "technologies": {
                        "type": "array"
                    },
                    "tls": {
                        "type": ["object", "null"]
                    },
                    "confidence": {
                        "type": "string"
                    },
                    "evidence_sources": {
                        "type": "array",
                        "items": {"type": "string"}
                    },
                    "priority": {
                        "type": [
                            "number", "string", "null"
                        ]
                    }
                }
            }
        }
    }
}


def make_state():
    """Create fabricated reconnaissance findings."""
    state = State(DOMAIN)

    hosts = {
        DOMAIN: "127.40.0.10",
        PORTAL: "127.40.0.20",
        "api.cartograph.example": "127.40.0.30",
        ADMIN: "127.40.0.40",
        "internal-svc.cartograph.example": "127.40.0.50",
        "mail.cartograph.example": "127.40.0.60"
    }

    for hostname, address in hosts.items():
        state.add_host(
            hostname,
            ip=address,
            source="dns",
            confidence="confirmed",
            scope_status="in_scope"
        )

    state.add_service(
        ADMIN,
        54321,
        source="portscan",
        status="open",
        service="http",
        product="nginx",
        version="1.18.0",
        confidence="confirmed"
    )

    state.add_service(
        PORTAL,
        443,
        source="portscan",
        status="open",
        service="https",
        product="nginx",
        version="1.18.0",
        confidence="confirmed"
    )

    state.add_technology(
        PORTAL,
        "Django",
        source="http",
        category="framework",
        version="3.2.18",
        confidence="declared"
    )

    state.add_certificate(
        PORTAL,
        443,
        source="tls",
        subject="CN=cartograph.example",
        issuer="CN=Cartograph Lab CA",
        san=[
            PORTAL,
            "internal-mgmt.cartograph.example"
        ],
        expiry="2027-01-01",
        self_signed=False,
        confidence="high"
    )

    state.modules_executed.extend([
        "dns", "subdomain", "portscan", "http", "tls"
    ])

    state.blocked_out_of_scope.append({
        "target": "assets.partner-cdn.test",
        "action": "HTTP asset reference",
        "reason": "out of scope"
    })

    return state


def test_output_files():
    """Verify that both output files are generated."""
    state = make_state()
    assets = CorrelationEngine().correlate(state)

    with TemporaryDirectory() as directory:
        generator = AttackSurfaceGenerator(directory)

        json_path, markdown_path = generator.generate(
            state, assets
        )

        assert json_path.exists()
        assert markdown_path.exists()

        assert json_path.name == "attack_surface.json"
        assert markdown_path.name == "attack_surface.md"

        assert json_path.stat().st_size > 0
        assert markdown_path.stat().st_size > 0


def test_json_schema():
    """Validate JSON without external schema files."""
    state = make_state()

    with TemporaryDirectory() as directory:
        generator = AttackSurfaceGenerator(directory)
        json_path, _ = generator.generate(state)

        document = json.loads(
            json_path.read_text(encoding="utf-8")
        )

        validate(
            instance=document,
            schema=ATTACK_SURFACE_SCHEMA
        )

        assert document["run"]["authorized_domain"] == DOMAIN
        assert len(document["assets"]) == 6


def test_enriched_asset():
    """Verify that all finding dimensions are preserved."""
    state = make_state()
    document = AttackSurfaceGenerator().build_map(state)

    portal = next(
        asset for asset in document["assets"]
        if asset["id"] == PORTAL
    )

    assert portal["hostnames"] == [PORTAL]
    assert portal["ips"] == ["127.40.0.20"]
    assert portal["ports"] == [443]

    assert portal["services"][0]["version"] == "1.18.0"
    assert portal["technologies"][0]["version"] == "3.2.18"

    assert portal["tls"]["certificates"]
    assert PORTAL in portal["tls"]["san"]

    assert set(portal["evidence_sources"]) == {
        "dns", "portscan", "http", "tls"
    }

    assert portal["network"]["hostnames"] == [PORTAL]

    assert portal["network"]["resolved_ips"] == [
        "127.40.0.20"
    ]

    assert portal["network"]["open_ports"] == [443]

    assert (
        portal["versions"]["services"][0]["version"]
        == "1.18.0"
    )

    assert (
        portal["versions"]["technologies"][0]["version"]
        == "3.2.18"
    )


def test_priority():
    """Verify that administrative targets rank first."""
    state = make_state()
    document = AttackSurfaceGenerator().build_map(state)

    assets = document["assets"]

    assert assets[0]["id"] == ADMIN

    scores = [
        asset["priority"] for asset in assets
    ]

    assert scores == sorted(scores, reverse=True)

    for asset in assets:
        assert asset["priority_reasons"]


def test_markdown_summary():
    """Verify the top five targets and report sections."""
    state = make_state()
    generator = AttackSurfaceGenerator()

    document = generator.build_map(state)
    markdown = generator.build_markdown(document)

    assert markdown.startswith("# Attack Surface Map")
    assert "## Top Five Priority Targets" in markdown
    assert "## Run Metadata" in markdown
    assert "## Asset Inventory" in markdown
    assert "## Detailed Findings" in markdown

    assert (
        "## Blocked Out-of-Scope References"
        in markdown
    )

    assert "## Limitations and Uncertainty" in markdown

    summary = markdown.split(
        "## Run Metadata", 1
    )[0]

    assert summary.count("### ") == 5
    assert summary.count("**Priority score:**") == 5
    assert "### 1. " + ADMIN in summary

    for asset in document["assets"][:5]:
        assert generator.clean_text(
            asset["id"]
        ) in summary

        assert generator.clean_text(
            " ".join(asset["priority_reasons"])
        ) in summary


def test_finding_confidence():
    """Preserve confidence and mark missing values."""
    state = make_state()

    state.add_service(
        DOMAIN,
        80,
        source="portscan",
        status="open",
        service="http"
    )

    document = AttackSurfaceGenerator().build_map(state)

    for asset in document["assets"]:
        for service in asset["services"]:
            assert "confidence" in service

        for technology in asset["technologies"]:
            assert "confidence" in technology

        tls = asset.get("tls") or {}

        for cert in tls.get("certificates", []):
            assert "confidence" in cert

    root = next(
        asset for asset in document["assets"]
        if asset["id"] == DOMAIN
    )

    assert root["services"][0]["confidence"] == "unknown"


def test_empty_state():
    """Generate valid reports for an empty state."""
    state = State(DOMAIN)

    with TemporaryDirectory() as directory:
        generator = AttackSurfaceGenerator(directory)

        json_path, markdown_path = generator.generate(
            state
        )

        document = json.loads(
            json_path.read_text(encoding="utf-8")
        )

        markdown = markdown_path.read_text(
            encoding="utf-8"
        )

        validate(
            instance=document,
            schema=ATTACK_SURFACE_SCHEMA
        )

        assert document["assets"] == []
        assert document["run"]["total_assets"] == 0

        assert (
            "No in-scope assets were identified."
            in markdown
        )


def test_partial_results():
    """Retain module failures and partial results."""
    state = make_state()

    state.failed_modules.append("tls")

    state.errors.append({
        "module": "tls",
        "target": PORTAL,
        "error": "Simulated timeout"
    })

    generator = AttackSurfaceGenerator()

    document = generator.build_map(state)
    markdown = generator.build_markdown(document)

    assert document["run"]["partial"]
    assert "tls" in document["run"]["failed_modules"]
    assert "Simulated timeout" in markdown
    assert "Partial results: Yes" in markdown


def test_scope_reporting():
    """Preserve blocked references without ranking them."""
    state = make_state()
    generator = AttackSurfaceGenerator()

    document = generator.build_map(state)
    markdown = generator.build_markdown(document)

    blocked = "assets.partner-cdn.test"

    assert document["run"]["blocked_out_of_scope"]

    assert blocked in markdown

    assert all(
        asset["id"] != blocked
        for asset in document["assets"]
    )


def test_no_mutation():
    """Verify that report generation preserves input data."""
    state = make_state()

    assets = CorrelationEngine().correlate(state)

    original_assets = deepcopy(assets)
    original_state = deepcopy(state.__dict__)

    generator = AttackSurfaceGenerator()

    generator.build_map(state, assets)

    assert assets == original_assets
    assert state.__dict__ == original_state


if __name__ == "__main__":
    test_output_files()
    test_json_schema()
    test_enriched_asset()
    test_priority()
    test_markdown_summary()
    test_finding_confidence()
    test_empty_state()
    test_partial_results()
    test_scope_reporting()
    test_no_mutation()

    print("attack-surface-json-md-valid")
