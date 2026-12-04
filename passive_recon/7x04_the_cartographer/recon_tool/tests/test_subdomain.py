#!/usr/bin/python3
"""Test subdomain discovery without network access."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import dns.resolver

from core.module_base import ModuleBase
from core.orchestrator import Orchestrator
from core.scope import ScopeGuard
from core.state import State
from modules.subdomain_module import SubdomainModule


class FakeDNSModule(ModuleBase):
    """Provide deterministic upstream DNS findings."""

    name = "dns"
    dependencies = ()

    def run(self, state):
        """Populate the shared state."""
        state.add_domain(
            "cartograph.example", source=self.name
        )

        state.add_host(
            "api.cartograph.example",
            "192.0.2.10",
            source=self.name
        )


class FakeResolver:
    """Simulate DNS with wildcard responses."""

    def __init__(self, wildcard=True):
        """Configure simulated DNS responses."""
        self.wildcard = wildcard
        self.calls = []

    def resolve(self, hostname, kind, search=False):
        """Return simulated DNS answers."""
        self.calls.append((hostname, kind))

        if kind == "AAAA":
            raise dns.resolver.NoAnswer()

        records = {
            "api.cartograph.example": "192.0.2.10",
            "internal-svc.cartograph.example": "192.0.2.20",
            "dev-api.cartograph.example": "192.0.2.30"
        }

        address = records.get(hostname)

        if address is None:
            if not self.wildcard:
                raise dns.resolver.NXDOMAIN()

            address = "192.0.2.99"

        return [SimpleNamespace(address=address)]


def create_fixtures(directory):
    """Create local test input files."""
    path = Path(directory)

    (path / "wordlist.txt").write_text(
        "api\ninternal-svc\nadmin\n",
        encoding="utf-8"
    )

    (path / "subfinder").mkdir()

    (path / "subfinder" / "cartograph.txt").write_text(
        "api.cartograph.example\n"
        "external.example\n",
        encoding="utf-8"
    )


def test_subdomain_module():
    """Verify hybrid discovery and wildcard filtering."""
    with TemporaryDirectory() as directory:
        create_fixtures(directory)

        state = State("cartograph.example")
        resolver = FakeResolver()

        module = SubdomainModule(
            resolver=resolver,
            reference_dir=directory
        )

        orchestrator = Orchestrator(
            [module, FakeDNSModule()]
        )

        orchestrator.run(state)

        assert state.modules_executed == [
            "dns", "subdomain"
        ]

        assert module.wildcard_ips == {"192.0.2.99"}

        assert "internal-svc.cartograph.example" in (
            module.discovered
        )

        assert "dev-api.cartograph.example" in (
            module.discovered
        )

        assert "admin.cartograph.example" not in (
            module.discovered
        )

        assert "external.example" not in state.hosts

        assert all(
            hostname != "external.example"
            for hostname, kind in resolver.calls
        )

        sources = state.hosts[
            "api.cartograph.example"
        ]["evidence_sources"]

        assert "dns" in sources
        assert "bruteforce" in sources
        assert "subfinder_fixture" in sources

        assert module.get_flags() == [
            "internal-svc.cartograph.example",
            "192.0.2.99"
        ]


def test_no_wildcard():
    """Verify detection when no wildcard exists."""
    state = State("cartograph.example")
    state.scope = ScopeGuard(
        state.authorized_domain, state
    )

    module = SubdomainModule(
        resolver=FakeResolver(wildcard=False)
    )

    assert module.detect_wildcard(state) == set()


def test_subfinder_scope():
    """Reject external and malformed discovery results."""
    state = State("cartograph.example")
    state.scope = ScopeGuard(
        state.authorized_domain, state
    )

    module = SubdomainModule()

    output = (
        "api.cartograph.example\n"
        "API.CARTOGRAPH.EXAMPLE.\n"
        "external.example\n"
        "cartograph.example.attacker.test\n"
    )

    assert module.parse_subfinder_output(
        state, output
    ) == {"api.cartograph.example"}

    assert len(state.blocked_out_of_scope) == 2


if __name__ == "__main__":
    test_subdomain_module()
    test_no_wildcard()
    test_subfinder_scope()

    print("subdomain-tests-passed")
