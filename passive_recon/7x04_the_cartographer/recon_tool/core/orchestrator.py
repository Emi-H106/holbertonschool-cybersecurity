#!/usr/bin/python3
"""Dependency-aware reconnaissance module orchestrator."""

from collections import deque
from subprocess import TimeoutExpired

from core.logger import get_logger
from core.module_base import ModuleBase
from core.scope import ScopeGuard, ScopeViolationError


class Orchestrator:
    """Register, validate and execute reconnaissance modules."""

    def __init__(self, modules, scope=None):
        """Initialize and validate the module registry."""
        self.modules = {}
        self.scope = scope
        self.logger = get_logger("recon.orchestrator")

        for module in modules:
            self._register(module)

        self.execution_order = self._topological_sort()

    def _register(self, module):
        """Register a module with a unique name."""
        if not isinstance(module, ModuleBase):
            raise TypeError("Module must inherit ModuleBase")

        if not isinstance(module.name, str) or not module.name:
            raise ValueError("Invalid module name")

        if module.name in self.modules:
            raise ValueError(
                "Duplicate module name: {}".format(module.name)
            )

        self.modules[module.name] = module

    def _topological_sort(self):
        """Resolve dependencies and detect circular dependency cycles."""
        in_degree = {}
        graph = {}

        for name in self.modules:
            in_degree[name] = 0
            graph[name] = []

        for name, module in self.modules.items():
            for dependency in dict.fromkeys(module.dependencies):
                if dependency not in self.modules:
                    raise ValueError(
                        "Missing dependency: {} requires {}".format(
                            name, dependency
                        )
                    )

                graph[dependency].append(name)
                in_degree[name] += 1

        queue = deque(
            name for name in self.modules
            if in_degree[name] == 0
        )

        order = []

        while queue:
            name = queue.popleft()
            order.append(name)

            for dependent in graph[name]:
                in_degree[dependent] -= 1

                if in_degree[dependent] == 0:
                    queue.append(dependent)

        # Detect a cycle caused by circular dependencies.
        if len(order) != len(self.modules):
            raise ValueError("Circular dependency detected")

        return order

    def _record_failure(self, state, name, reason, status):
        """Record a failed, blocked or skipped module."""
        state.failed_modules.append(name)

        state.errors.append({
            "module": name,
            "error": reason
        })

        state.execution_history.append({
            "module": name,
            "status": status
        })

    def _check_module_scope(self, module, state):
        """Validate declared targets before running a module."""
        targets = getattr(module, "targets", None)

        if targets is None:
            targets = (state.authorized_domain,)

        if isinstance(targets, str):
            targets = (targets,)

        for target in targets:
            self.scope.require(target, module.name)

    def run(self, state):
        """Execute modules with scope and error protection."""
        if self.scope is None:
            self.scope = ScopeGuard(
                state.authorized_domain,
                state
            )

        if self.scope.authorized_domain != state.authorized_domain:
            raise ValueError("Scope and state domain mismatch")

        self.scope.state = state
        state.scope = self.scope

        completed = set()

        self.logger.info("Starting reconnaissance pipeline")

        for name in self.execution_order:
            module = self.modules[name]

            missing = [
                dependency
                for dependency in module.dependencies
                if dependency not in completed
            ]

            if missing:
                reason = "Failed dependencies: {}".format(
                    ", ".join(missing)
                )

                self.logger.warning(
                    "Skipping module %s: %s",
                    name,
                    reason
                )

                self._record_failure(
                    state,
                    name,
                    reason,
                    "skipped"
                )

                continue

            try:
                self._check_module_scope(module, state)

                self.logger.info(
                    "Starting module: %s",
                    name
                )

                module.run(state)

            except ScopeViolationError as error:
                self.logger.warning(
                    "Module blocked: %s: %s",
                    name,
                    error
                )

                self._record_failure(
                    state,
                    name,
                    str(error),
                    "blocked"
                )

                continue

            except (TimeoutError, TimeoutExpired) as error:
                reason = "Module timeout: {}".format(error)

                self.logger.error(
                    "Timeout in module %s: %s",
                    name,
                    error
                )

                self._record_failure(
                    state,
                    name,
                    reason,
                    "failed"
                )

                self.logger.info(
                    "Preserving partial results and "
                    "continuing pipeline after timeout"
                )

                continue

            except ConnectionError as error:
                reason = "Network failure: {}".format(error)

                self.logger.error(
                    "Network failure in module %s: %s",
                    name,
                    error
                )

                self._record_failure(
                    state,
                    name,
                    reason,
                    "failed"
                )

                self.logger.info(
                    "Preserving partial results and "
                    "continuing pipeline after network failure"
                )

                continue

            except Exception as error:
                self.logger.error(
                    "Module failed: %s: %s",
                    name,
                    error
                )

                self._record_failure(
                    state,
                    name,
                    str(error),
                    "failed"
                )

                continue

            completed.add(name)

            state.modules_executed.append(name)

            state.execution_history.append({
                "module": name,
                "status": "success"
            })

            self.logger.info(
                "Module completed: %s",
                name
            )

        self.logger.info(
            "Pipeline execution completed"
        )

        return state
