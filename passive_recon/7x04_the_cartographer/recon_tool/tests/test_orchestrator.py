#!/usr/bin/python3
"""Test dependency resolution and pipeline execution."""

from core.module_base import ModuleBase
from core.orchestrator import Orchestrator
from core.state import State


class StubModuleA(ModuleBase):
    """Module without dependencies."""

    name = "a"
    dependencies = ()

    def run(self, state):
        """Register the initial domain."""
        state.add_domain(
            "cartograph.example",
            source=self.name
        )


class StubModuleB(ModuleBase):
    """Module depending on A."""

    name = "b"
    dependencies = ("a",)

    def run(self, state):
        """Verify A's findings and register a host."""
        assert "cartograph.example" in state.domains

        state.add_host(
            "api.cartograph.example",
            "192.0.2.10",
            source=self.name
        )


class StubModuleC(ModuleBase):
    """Another module depending on A."""

    name = "c"
    dependencies = ("a",)

    def run(self, state):
        """Verify A's findings and register a subdomain."""
        assert "cartograph.example" in state.domains

        state.add_subdomain(
            "api.cartograph.example",
            source=self.name
        )


class StubModuleD(ModuleBase):
    """Module depending on B and C."""

    name = "d"
    dependencies = ("b", "c")

    def run(self, state):
        """Verify findings produced by B and C."""
        assert "api.cartograph.example" in state.hosts
        assert "api.cartograph.example" in state.subdomains

        state.add_service(
            "api.cartograph.example",
            443,
            source=self.name,
            service="https"
        )


class CycleModuleA(ModuleBase):
    """First module in a circular dependency."""

    name = "cycle_a"
    dependencies = ("cycle_b",)

    def run(self, state):
        """This module must never execute."""
        raise AssertionError("Circular module executed")


class CycleModuleB(ModuleBase):
    """Second module in a circular dependency."""

    name = "cycle_b"
    dependencies = ("cycle_a",)

    def run(self, state):
        """This module must never execute."""
        raise AssertionError("Circular module executed")


class FailingModuleB(StubModuleB):
    """Simulate a module execution failure."""

    def run(self, state):
        """Raise an intentional error."""
        raise RuntimeError("Simulated module failure")


def check_pipeline():
    """Verify dependency resolution and shared state."""
    state = State("cartograph.example")

    modules = [
        StubModuleD(),
        StubModuleC(),
        StubModuleB(),
        StubModuleA()
    ]

    orchestrator = Orchestrator(modules)
    result = orchestrator.run(state)

    order = state.modules_executed

    assert result is state
    assert len(order) == 4
    assert set(order) == {"a", "b", "c", "d"}

    assert order.index("a") < order.index("b")
    assert order.index("a") < order.index("c")
    assert order.index("b") < order.index("d")
    assert order.index("c") < order.index("d")

    assert order == orchestrator.execution_order
    assert len(state.domains) == 1
    assert len(state.hosts) == 1
    assert len(state.subdomains) == 1
    assert len(state.services) == 1

    assert not state.failed_modules
    assert not state.errors

    assert len(state.execution_history) == 4

    for entry in state.execution_history:
        assert entry["status"] == "success"

    return order


def test_orchestrator():
    """Test normal pipeline execution."""
    check_pipeline()


def test_circular_dependency():
    """Verify circular dependencies are rejected."""
    try:
        Orchestrator([CycleModuleA(), CycleModuleB()])
    except ValueError as error:
        assert "Circular dependency" in str(error)
    else:
        raise AssertionError("Circular dependency was accepted")


def test_missing_dependency():
    """Verify missing dependencies are rejected."""
    try:
        Orchestrator([StubModuleB()])
    except ValueError as error:
        assert "Missing dependency" in str(error)
    else:
        raise AssertionError("Missing dependency was accepted")


def test_duplicate_module():
    """Verify duplicate module names are rejected."""
    try:
        Orchestrator([StubModuleA(), StubModuleA()])
    except ValueError as error:
        assert "Duplicate module name" in str(error)
    else:
        raise AssertionError("Duplicate module was accepted")


def test_module_failure():
    """Verify safe continuation after a module failure."""
    state = State("cartograph.example")

    modules = [
        StubModuleD(),
        StubModuleC(),
        FailingModuleB(),
        StubModuleA()
    ]

    orchestrator = Orchestrator(modules)
    orchestrator.run(state)

    assert state.modules_executed == ["a", "c"]
    assert state.failed_modules == ["b", "d"]
    assert len(state.errors) == 2

    statuses = {
        entry["module"]: entry["status"]
        for entry in state.execution_history
    }

    assert statuses["a"] == "success"
    assert statuses["b"] == "failed"
    assert statuses["c"] == "success"
    assert statuses["d"] == "skipped"

    assert len(state.domains) == 1
    assert len(state.subdomains) == 1
    assert len(state.services) == 0


if __name__ == "__main__":
    order = check_pipeline()
    test_circular_dependency()
    test_missing_dependency()
    test_duplicate_module()
    test_module_failure()

    print("dependency-{}".format("-".join(order)))
