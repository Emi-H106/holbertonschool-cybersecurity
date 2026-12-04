#!/usr/bin/python3
"""Tests for the Nmap port scan module."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from core.scope import ScopeGuard
from core.state import State
from modules.portscan_module import PortscanModule


REFERENCE = (
    Path(__file__).resolve().parents[2] / "reference"
)


def make_state():
    """Create a state with an authorized scope."""
    state = State("cartograph.example")
    state.scope = ScopeGuard(
        state.authorized_domain, state
    )
    return state


def test_parse_valid_xml():
    """Parse the supplied valid Nmap XML fixture."""
    state = make_state()
    module = PortscanModule()

    output = (
        REFERENCE / "nmap" / "sample.xml"
    ).read_text(encoding="utf-8")

    findings = module.parse_xml(
        state, "127.40.0.20", output
    )

    assert len(findings) == 2

    assert findings[0]["port"] == 80
    assert findings[0]["product"] == "nginx"
    assert findings[0]["version"] == "1.18.0"
    assert findings[0]["confidence"] == "confirmed"

    assert findings[1]["port"] == 443
    assert findings[1]["confidence"] == "suspected"


def test_parse_malformed_xml():
    """Handle truncated XML without crashing."""
    state = make_state()
    module = PortscanModule()

    output = (
        REFERENCE / "malformed" / "truncated.xml"
    ).read_text(encoding="utf-8")

    findings = module.parse_xml(
        state, "127.40.0.40", output
    )

    assert findings == []
    assert state.errors


def test_partial_xml():
    """Preserve complete ports before XML truncation."""
    state = make_state()
    module = PortscanModule()

    output = """
    <nmaprun>
      <host>
        <address addr="127.40.0.20" addrtype="ipv4"/>
        <ports>
          <port protocol="tcp" portid="80">
            <state state="open"/>
            <service name="http" product="nginx"
                     version="1.18.0" method="probed"
                     conf="10"/>
          </port>
          <port protocol="tcp" portid="443">
    """

    findings = module.parse_xml(
        state, "127.40.0.20", output
    )

    assert len(findings) == 1
    assert findings[0]["port"] == 80
    assert state.errors


def test_low_confidence():
    """Mark low-confidence versions as suspected."""
    state = make_state()
    module = PortscanModule()

    output = """
    <nmaprun>
      <host>
        <address addr="127.40.0.20" addrtype="ipv4"/>
        <ports>
          <port protocol="tcp" portid="8080">
            <state state="open"/>
            <service name="http" product="ExampleServer"
                     version="1.0" method="probed"
                     conf="5"/>
          </port>
          <port protocol="tcp" portid="22">
            <state state="closed"/>
          </port>
        </ports>
      </host>
    </nmaprun>
    """

    findings = module.parse_xml(
        state, "127.40.0.20", output
    )

    assert len(findings) == 1
    assert findings[0]["confidence"] == "suspected"
    assert findings[0]["nmap_confidence"] == 5


def test_scope_and_deduplication():
    """Reject external and wildcard targets."""
    state = make_state()
    module = PortscanModule()

    state.add_domain(
        "cartograph.example",
        wildcard_ips=["127.40.0.70"]
    )

    state.add_host(
        "cartograph.example", ip="127.40.0.10"
    )

    state.add_host(
        "www.cartograph.example", ip="127.40.0.10"
    )

    state.add_host(
        "fake.cartograph.example", ip="127.40.0.70"
    )

    state.add_host(
        "external.example", ip="192.0.2.10"
    )

    state.add_host(
        "unsafe.cartograph.example", ip="192.0.2.20"
    )

    targets = module.collect_targets(state)

    assert len(targets) == 1

    assert targets["127.40.0.10"] == {
        "cartograph.example",
        "www.cartograph.example"
    }

    assert len(state.blocked_out_of_scope) == 2


def test_nmap_invocation():
    """Verify subprocess arguments without network access."""
    state = make_state()
    module = PortscanModule()

    state.add_host(
        "portal.cartograph.example",
        ip="127.40.0.20"
    )

    module.collect_targets(state)

    result = SimpleNamespace(
        returncode=0,
        stdout="<nmaprun/>",
        stderr=""
    )

    with patch(
        "modules.portscan_module.subprocess.run",
        return_value=result
    ) as mocked_run:

        output = module.run_nmap(
            state, "127.40.0.20"
        )

        assert output == "<nmaprun/>"

        command = mocked_run.call_args.args[0]

        assert "-sT" in command
        assert "-sV" in command
        assert "-p-" in command
        assert "-oX" in command
        assert "-T3" in command
        assert command[-1] == "127.40.0.20"

        assert not mocked_run.call_args.kwargs.get(
            "shell", False
        )


def test_state_integration():
    """Verify deduplicated service storage."""
    state = make_state()
    module = PortscanModule()

    output = (
        REFERENCE / "nmap" / "sample.xml"
    ).read_text(encoding="utf-8")

    findings = module.parse_xml(
        state, "127.40.0.20", output
    )

    for _ in range(2):
        module.save_findings(
            state,
            "portal.cartograph.example",
            "127.40.0.20",
            findings
        )

    assert len(state.services) == 2

    key = ("portal.cartograph.example", 80, "tcp")

    assert state.services[key]["product"] == "nginx"
    assert state.services[key]["version"] == "1.18.0"

    assert state.services[key]["evidence_sources"] == [
        "portscan"
    ]
