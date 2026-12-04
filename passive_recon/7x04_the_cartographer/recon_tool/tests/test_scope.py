#!/usr/bin/python3
"""Test scope enforcement and operational discipline."""

from core.module_base import ModuleBase
from core.orchestrator import Orchestrator
from core.scope import ScopeGuard, ScopeViolationError
from core.state import State


class AllowedModule(ModuleBase):
    """Simulate an authorized module."""

    name = "allowed"
    dependencies = ()
    targets = ("api.cartograph.example",)

    def run(self, state):
        """Record an authorized action."""
        state.add_host(
            "api.cartograph.example",
            source=self.name
        )


class BlockedModule(ModuleBase):
    """Simulate a module targeting an unauthorized domain."""

    name = "blocked"
    dependencies = ()
    targets = ("external.example",)

    def __init__(self):
        """Track whether the module was executed."""
        self.executed = False

    def run(self, state):
        """This method must never be called."""
        self.executed = True


class DynamicTargetModule(ModuleBase):
    """Simulate an out-of-scope target discovered at runtime."""

    name = "dynamic"
    dependencies = ()

    def __init__(self):
        """Track whether the operation was executed."""
        self.executed = False

    def operation(self, target):
        """Simulate a network operation."""
        self.executed = True

    def run(self, state):
        """Attempt an unauthorized guarded operation."""
        state.scope.execute(
            "external.example",
            self.operation
        )


class FailingModule(ModuleBase):
    """Simulate an unexpected module failure."""

    name = "failing"
    dependencies = ()

    def run(self, state):
        """Raise an intentional exception."""
        raise RuntimeError("Simulated module failure")


def test_domain_scope():
    """Verify authorized and unauthorized hostnames."""
    scope = ScopeGuard("cartograph.example")

    allowed = [
        "cartograph.example",
        "api.cartograph.example",
        "portal.cartograph.example",
        "dev.api.cartograph.example",
        "CARTOGRAPH.EXAMPLE",
        "cartograph.example."
    ]

    blocked = [
        "external.example",
        "fakecartograph.example",
        "cartograph.example.attacker.test",
        "cartograph.example@external.example",
        "https://cartograph.example",
        "-invalid.cartograph.example",
        "invalid..cartograph.example",
        "*.cartograph.example",
        "",
        None
    ]

    for target in allowed:
        assert scope.check(target) is True

    for target in blocked:
        assert scope.check(target) is False


def test_ip_scope():
    """Verify that only approved IP addresses are accepted."""
    scope = ScopeGuard("cartograph.example")

    assert not scope.check("192.0.2.10")
    assert not scope.check("2001:db8::10")

    assert scope.register_resolved_ip(
        "api.cartograph.example",
        "192.0.2.10"
    )

    assert scope.register_resolved_ip(
        "api.cartograph.example",
        "2001:db8::10"
    )

    assert scope.check("192.0.2.10")
    assert scope.check("2001:db8::10")

    assert not scope.check("192.0.2.99")
    assert not scope.check("2001:db8::99")

    assert not scope.register_resolved_ip(
        "external.example",
        "192.0.2.99"
    )

    assert not scope.check("192.0.2.99")


def test_blocked_action():
    """Verify that an unauthorized action is never executed."""
    state = State("cartograph.example")
    scope = ScopeGuard(state.authorized_domain, state)
    calls = []

    def operation(target):
        """Record a simulated operation."""
        calls.append(target)

    scope.execute("api.cartograph.example", operation)

    try:
        scope.execute("external.example", operation)

    except ScopeViolationError:
        pass

    else:
        raise AssertionError("Out-of-scope action was accepted")

    assert calls == ["api.cartograph.example"]

    assert any(
        item["target"] == "external.example"
        for item in state.blocked_out_of_scope
    )


def test_orchestrator_scope():
    """Verify that an unauthorized module never runs."""
    state = State("cartograph.example")
    blocked = BlockedModule()

    orchestrator = Orchestrator([
        blocked,
        AllowedModule()
    ])

    orchestrator.run(state)

    assert blocked.executed is False
    assert state.modules_executed == ["allowed"]
    assert state.failed_modules == ["blocked"]

    assert any(
        item["target"] == "external.example"
        for item in state.blocked_out_of_scope
    )

    assert state.execution_history[0]["status"] == "blocked"


def test_dynamic_scope():
    """Verify that dynamically discovered targets are checked."""
    state = State("cartograph.example")
    dynamic = DynamicTargetModule()

    orchestrator = Orchestrator([
        dynamic,
        AllowedModule()
    ])

    orchestrator.run(state)

    assert dynamic.executed is False
    assert state.failed_modules == ["dynamic"]
    assert state.modules_executed == ["allowed"]
    assert state.execution_history[0]["status"] == "blocked"


def test_error_handling():
    """Verify that a module failure does not stop the pipeline."""
    state = State("cartograph.example")

    orchestrator = Orchestrator([
        FailingModule(),
        AllowedModule()
    ])

    orchestrator.run(state)

    assert state.failed_modules == ["failing"]
    assert state.modules_executed == ["allowed"]
    assert len(state.errors) == 1

    assert state.execution_history[0]["status"] == "failed"
    assert state.execution_history[1]["status"] == "success"


if __name__ == "__main__":
    test_domain_scope()
    test_ip_scope()
    test_blocked_action()
    test_orchestrator_scope()
    test_dynamic_scope()
    test_error_handling()

    print("scope-blocked-pipeline-continued")
