#!/usr/bin/python3
"""Test robustness and edge cases of the reconnaissance tool."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from core.module_base import ModuleBase
from core.state import State
from core.scope import ScopeGuard
from core.orchestrator import Orchestrator
from core.correlation import CorrelationEngine

from modules.portscan_module import PortscanModule
from output.attack_surface import AttackSurfaceGenerator


DOMAIN = "cartograph.example"
HOST = "portal.cartograph.example"
ADDRESS = "127.40.0.20"

PROJECT_ROOT = Path(__file__).resolve().parents[1]


PARTIAL_XML = """
<nmaprun>
    <host>
        <status state="up"/>
        <address addr="127.40.0.20" addrtype="ipv4"/>
        <ports>
            <port protocol="tcp" portid="80">
                <state state="open"/>
                <service name="http"
                         product="nginx"
                         version="1.18.0"
                         method="probed"
                         conf="10"/>
            </port>
            <port protocol="tcp" portid="443">
                <state state="open"/>
"""


class SuccessfulModule(ModuleBase):
    """A module that produces a valid finding."""

    name = "successful"
    dependencies = ()

    def run(self, state):
        """Store an authorized host."""
        state.add_host(
            HOST,
            ip=ADDRESS,
            source=self.name,
            scope_status="in_scope"
        )


class TimeoutModule(ModuleBase):
    """Simulate a module that times out."""

    name = "timeout"
    dependencies = ("successful",)

    def run(self, state):
        """Preserve a finding before raising a timeout."""
        state.add_technology(
            HOST,
            "nginx",
            source=self.name,
            version="1.18.0",
            confidence="declared"
        )

        raise TimeoutError("Simulated module timeout")


class RecoveryModule(ModuleBase):
    """An independent module that can continue safely."""

    name = "recovery"
    dependencies = ("successful",)

    def run(self, state):
        """Store evidence that the pipeline continued."""
        state.add_service(
            HOST,
            443,
            source=self.name,
            status="open",
            service="https"
        )


class DependentModule(ModuleBase):
    """A module that requires the failed module."""

    name = "dependent"
    dependencies = ("timeout",)

    def run(self, state):
        """This module must not execute."""
        raise AssertionError(
            "Failed dependency was not respected"
        )


class NetworkFailureModule(ModuleBase):
    """Simulate a network failure after collecting data."""

    name = "network_failure"
    dependencies = ("successful",)

    def run(self, state):
        """Preserve an open port before connectivity is lost."""
        state.add_service(
            HOST,
            80,
            source=self.name,
            status="open",
            service="http",
            product="nginx",
            version="1.18.0"
        )

        raise ConnectionError(
            "Simulated network failure mid-scan"
        )


def make_state():
    """Create an isolated state with an authorized scope."""
    state = State(DOMAIN)

    scope = ScopeGuard(
        DOMAIN,
        state=state
    )

    state.scope = scope

    return state


def test_non_resolving_domain():
    """Verify graceful rejection of a nonexistent domain."""
    result = subprocess.run(
        [
            sys.executable,
            "recon.py",
            "--domain",
            "nonexistent.invalid"
        ],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        timeout=15,
        check=False
    )

    assert result.returncode == 1, result.stderr
    assert "Traceback" not in result.stderr, result.stderr
    assert result.stdout.strip() == ""

    assert (
        "Unauthorized target domain"
        in result.stderr
    ), result.stderr


def test_dns_resolution_failure():
    """Simulate NXDOMAIN without external dependencies."""
    script = """
import runpy
import sys
import types
from unittest.mock import Mock

dns = types.ModuleType("dns")
dns.__path__ = []

exception = types.ModuleType("dns.exception")
resolver = types.ModuleType("dns.resolver")


class DNSException(Exception):
    pass


class Timeout(DNSException):
    pass


class NXDOMAIN(DNSException):
    pass


class NoAnswer(DNSException):
    pass


exception.DNSException = DNSException
exception.Timeout = Timeout

resolver.NXDOMAIN = NXDOMAIN
resolver.NoAnswer = NoAnswer

fake_resolver = Mock()
fake_resolver.resolve.side_effect = NXDOMAIN()

resolver.Resolver = Mock(
    return_value=fake_resolver
)

dns.exception = exception
dns.resolver = resolver

sys.modules["dns"] = dns
sys.modules["dns.exception"] = exception
sys.modules["dns.resolver"] = resolver

sys.argv = [
    "recon.py",
    "--domain",
    "cartograph.example"
]

try:
    runpy.run_path(
        "recon.py",
        run_name="__main__"
    )
except SystemExit as error:
    fake_resolver.resolve.assert_called_once_with(
        "cartograph.example",
        "A",
        search=False
    )
    raise
"""

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            script
        ],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        timeout=15,
        check=False
    )

    assert result.returncode == 1, result.stderr
    assert "Traceback" not in result.stderr, result.stderr
    assert result.stdout.strip() == ""

    assert (
        "Domain does not resolve"
        in result.stderr
    ), result.stderr


def test_module_timeout():
    """Verify that a timeout does not stop independent modules."""
    state = make_state()

    modules = [
        SuccessfulModule(),
        TimeoutModule(),
        RecoveryModule(),
        DependentModule()
    ]

    orchestrator = Orchestrator(
        modules,
        scope=state.scope
    )

    orchestrator.run(state)

    assert "successful" in state.modules_executed
    assert "timeout" in state.failed_modules
    assert "recovery" in state.modules_executed

    assert "dependent" not in state.modules_executed

    assert (
        HOST,
        "nginx"
    ) in state.technologies

    assert (
        HOST,
        443,
        "tcp"
    ) in state.services

    assert any(
        "timeout" in str(error).lower()
        for error in state.errors
    )


def test_network_failure():
    """Preserve findings after a simulated connection failure."""
    state = make_state()

    modules = [
        SuccessfulModule(),
        NetworkFailureModule(),
        RecoveryModule()
    ]

    orchestrator = Orchestrator(
        modules,
        scope=state.scope
    )

    orchestrator.run(state)

    assert "network_failure" in state.failed_modules
    assert "recovery" in state.modules_executed

    assert (
        HOST,
        80,
        "tcp"
    ) in state.services

    assert (
        HOST,
        443,
        "tcp"
    ) in state.services

    assert any(
        "network failure" in str(error).lower()
        for error in state.errors
    )


def test_portscan_timeout():
    """Preserve complete XML records after an nmap timeout."""
    state = make_state()

    state.add_host(
        HOST,
        ip=ADDRESS,
        source="dns",
        scope_status="in_scope"
    )

    state.scope.register_resolved_ip(
        HOST,
        ADDRESS
    )

    module = PortscanModule()

    failure = subprocess.TimeoutExpired(
        cmd=["nmap"],
        timeout=1,
        output=PARTIAL_XML.encode("utf-8")
    )

    with patch(
        "modules.portscan_module.subprocess.run",
        side_effect=failure
    ):
        module.run(state)

    assert (
        HOST,
        80,
        "tcp"
    ) in state.services

    service = state.services[
        (HOST, 80, "tcp")
    ]

    assert service["version"] == "1.18.0"
    assert service["status"] == "open"

    assert (
        HOST,
        443,
        "tcp"
    ) not in state.services

    assert state.errors


def test_malformed_xml():
    """Verify that malformed third-party output is handled."""
    state = make_state()
    module = PortscanModule()

    malformed = "<nmaprun><host><invalid>"

    findings = module.parse_xml(
        state,
        ADDRESS,
        malformed
    )

    assert findings == []
    assert state.errors


def test_empty_state():
    """Verify that empty findings produce valid output files."""
    state = make_state()

    assets = CorrelationEngine().correlate(state)

    assert assets == []

    with TemporaryDirectory() as directory:
        generator = AttackSurfaceGenerator(directory)

        json_path, markdown_path = generator.generate(
            state,
            assets
        )

        assert json_path.exists()
        assert markdown_path.exists()

        document = json.loads(
            json_path.read_text(encoding="utf-8")
        )

        markdown = markdown_path.read_text(
            encoding="utf-8"
        )

        assert document["assets"] == []

        assert (
            document["run"]["authorized_domain"]
            == DOMAIN
        )

        assert document["run"]["total_assets"] == 0

        assert (
            "No in-scope assets were identified."
            in markdown
        )

        assert "# Attack Surface Map" in markdown


def test_partial_output():
    """Verify that partial findings remain in the final map."""
    state = make_state()

    modules = [
        SuccessfulModule(),
        NetworkFailureModule(),
        RecoveryModule()
    ]

    orchestrator = Orchestrator(
        modules,
        scope=state.scope
    )

    orchestrator.run(state)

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

        assert document["run"]["partial"]

        assert (
            "network_failure"
            in document["run"]["failed_modules"]
        )

        assert document["run"]["errors"]

        portal = next(
            asset for asset in document["assets"]
            if asset["id"] == HOST
        )

        assert 80 in portal["ports"]
        assert 443 in portal["ports"]

        assert "Partial results: Yes" in markdown


if __name__ == "__main__":
    test_non_resolving_domain()
    test_dns_resolution_failure()
    test_module_timeout()
    test_network_failure()
    test_portscan_timeout()
    test_malformed_xml()
    test_empty_state()
    test_partial_output()

    print("edge-cases-handled-gracefully")
