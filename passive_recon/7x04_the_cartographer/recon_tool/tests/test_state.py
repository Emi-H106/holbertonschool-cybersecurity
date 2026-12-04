#!/usr/bin/python3
"""Test the module interface and shared state."""

from core.module_base import ModuleBase
from core.state import State


class StubModuleA(ModuleBase):
    """First simulated reconnaissance module."""

    name = "stub_a"
    dependencies = ()

    def run(self, state):
        """Register initial reconnaissance findings."""
        state.add_domain(
            "cartograph.example",
            source=self.name
        )

        state.add_host(
            "cartograph.example",
            "192.0.2.10",
            source=self.name
        )

        state.add_host(
            "api.cartograph.example",
            "192.0.2.20",
            source=self.name
        )


class StubModuleB(ModuleBase):
    """Second simulated reconnaissance module."""

    name = "stub_b"
    dependencies = ("stub_a",)

    def run(self, state):
        """Register additional findings and one duplicate host."""
        state.add_host(
            "API.Cartograph.Example.",
            "192.0.2.20",
            source=self.name,
            ports=[443]
        )

        state.add_host(
            "portal.cartograph.example",
            "192.0.2.30",
            source=self.name
        )

        state.add_subdomain(
            "api.cartograph.example",
            source=self.name
        )

        state.add_service(
            "api.cartograph.example",
            443,
            source=self.name,
            service="https"
        )

        state.add_certificate(
            "api.cartograph.example",
            source=self.name,
            subject="api.cartograph.example"
        )

        state.add_technology(
            "api.cartograph.example",
            "nginx",
            source=self.name
        )


def check_state():
    """Verify deduplication and preservation of findings."""
    state = State("cartograph.example")

    module_a = StubModuleA()
    module_b = StubModuleB()

    assert isinstance(module_a, ModuleBase)
    assert isinstance(module_b, ModuleBase)

    module_a.run(state)
    assert len(state.hosts) == 2

    module_b.run(state)
    assert len(state.hosts) == 3

    host = state.hosts["api.cartograph.example"]

    assert host["ips"] == ["192.0.2.20"]
    assert host["ports"] == [443]
    assert host["evidence_sources"] == ["stub_a", "stub_b"]

    assert len(state.domains) == 1
    assert len(state.subdomains) == 1
    assert len(state.services) == 1
    assert len(state.certificates) == 1
    assert len(state.technologies) == 1

    return state


def test_state():
    """Run the shared state test with pytest."""
    check_state()


if __name__ == "__main__":
    result = check_state()
    print("dedup-4-to-{}".format(len(result.hosts)))
