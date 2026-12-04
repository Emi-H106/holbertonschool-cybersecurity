#!/usr/bin/python3
"""Tests for asset correlation and enrichment."""

from copy import deepcopy

from core.state import State
from core.correlation import CorrelationEngine


DOMAIN = "cartograph.example"
HOST = "portal.cartograph.example"
IP = "127.40.0.20"


def make_state():
    """Create three cross-referenced module findings."""
    state = State(DOMAIN)

    # Finding 1: DNS identifies the hostname and IP.
    state.add_host(
        HOST,
        ip=IP,
        source="dns",
        confidence="confirmed"
    )

    # Finding 2: portscan reports the resolved IP.
    state.add_service(
        IP,
        443,
        source="portscan",
        status="open",
        service="https",
        product="nginx",
        version="1.18.0",
        confidence="confirmed"
    )

    # Finding 3: TLS confirms the hostname in the SAN.
    state.add_certificate(
        HOST,
        443,
        source="tls",
        subject="CN=portal.cartograph.example",
        issuer="CN=Cartograph Lab CA",
        san=[
            HOST,
            "internal-mgmt.cartograph.example"
        ],
        expiry="2027-01-01",
        self_signed=False,
        confidence="high"
    )

    return state


def test_correlation():
    """Merge three findings into one enriched asset."""
    state = make_state()
    engine = CorrelationEngine()

    assets = engine.correlate(state)

    assert len(assets) == 1

    asset = assets[0]

    assert asset["id"] == HOST
    assert asset["hostnames"] == [HOST]
    assert asset["ips"] == [IP]
    assert asset["ports"] == [443]

    assert len(asset["services"]) == 1

    assert asset["services"][0]["product"] == "nginx"
    assert asset["services"][0]["version"] == "1.18.0"

    assert asset["tls"] is not None

    assert HOST in asset["tls"]["san"]

    assert (
        "internal-mgmt.cartograph.example"
        in asset["tls"]["san"]
    )

    assert set(asset["evidence_sources"]) == {
        "dns", "portscan", "tls"
    }


def test_http_enrichment():
    """Attach HTTP fingerprints to an existing asset."""
    state = make_state()

    state.add_technology(
        HOST,
        "Django",
        source="http",
        version="3.2.18",
        category="framework",
        confidence="declared"
    )

    assets = CorrelationEngine().correlate(state)

    assert len(assets) == 1

    asset = assets[0]

    assert len(asset["technologies"]) == 1

    assert (
        asset["technologies"][0]["technology"]
        == "django"
    )

    assert (
        asset["technologies"][0]["version"]
        == "3.2.18"
    )

    assert "http" in asset["evidence_sources"]


def test_shared_ip():
    """Do not merge distinct virtual hosts."""
    state = State(DOMAIN)

    state.add_host(
        DOMAIN,
        ip="127.40.0.10",
        source="dns"
    )

    state.add_host(
        "www.cartograph.example",
        ip="127.40.0.10",
        source="subdomain"
    )

    assets = CorrelationEngine().correlate(state)

    assert len(assets) == 2

    assert (
        "www.cartograph.example"
        in assets[0]["related_assets"]["shared_ip"]
    )

    assert (
        DOMAIN
        in assets[1]["related_assets"]["shared_ip"]
    )


def test_certificate_san():
    """Preserve SAN relationships without false merging."""
    state = make_state()

    state.add_host(
        "api.cartograph.example",
        ip="127.40.0.30",
        source="dns"
    )

    state.add_certificate(
        HOST,
        443,
        source="tls",
        san=[
            "api.cartograph.example",
            "assets.partner-cdn.test"
        ]
    )

    assets = CorrelationEngine().correlate(state)

    assert len(assets) == 2

    portal = next(
        asset for asset in assets
        if asset["id"] == HOST
    )

    assert (
        "api.cartograph.example"
        in portal["related_assets"]["certificate_san"]
    )

    assert (
        "assets.partner-cdn.test"
        in portal["tls"]["out_of_scope_san"]
    )


def test_duplicates():
    """Prevent duplicate service and host records."""
    state = make_state()

    state.add_host(
        "PORTAL.CARTOGRAPH.EXAMPLE.",
        ip=IP,
        source="subdomain"
    )

    state.add_service(
        IP,
        443,
        source="portscan",
        status="open",
        service="https"
    )

    assets = CorrelationEngine().correlate(state)

    assert len(assets) == 1
    assert assets[0]["ips"] == [IP]
    assert assets[0]["ports"] == [443]
    assert len(assets[0]["services"]) == 1


def test_empty_state():
    """Handle an empty state without errors."""
    state = State(DOMAIN)

    assert CorrelationEngine().correlate(state) == []


def test_scope():
    """Exclude unrelated hostnames from the asset map."""
    state = make_state()

    state.add_host(
        "external.example",
        ip="192.0.2.10",
        source="test"
    )

    state.add_host(
        "cartograph.example.attacker.test",
        ip="192.0.2.20",
        source="test"
    )

    assets = CorrelationEngine().correlate(state)

    assert len(assets) == 1
    assert assets[0]["id"] == HOST


def test_partial_results():
    """Retain partial findings and recorded errors."""
    state = make_state()

    state.failed_modules.append("http")

    state.errors.append({
        "module": "http",
        "target": HOST,
        "error": "Simulated timeout"
    })

    assets = CorrelationEngine().correlate(state)

    assert len(assets) == 1
    assert assets[0]["partial"]
    assert len(assets[0]["errors"]) == 1


def test_deterministic_output():
    """Verify repeatability without mutating state."""
    state = make_state()
    original = deepcopy(state.__dict__)

    engine = CorrelationEngine()

    first = engine.correlate(state)
    second = engine.correlate(state)

    assert first == second
    assert state.__dict__ == original


if __name__ == "__main__":
    test_correlation()
    test_http_enrichment()
    test_shared_ip()
    test_certificate_san()
    test_duplicates()
    test_empty_state()
    test_scope()
    test_partial_results()
    test_deterministic_output()

    print("correlation-3-to-1")
