#!/usr/bin/python3
"""Dependency-aware reconnaissance module orchestrator."""

from collections import deque
import logging

from core.module_base import ModuleBase


class Orchestrator:
    """Register, validate and execute reconnaissance modules."""

    def __init__(self, modules):
        """Initialize and validate the module registry."""
        self.modules = {}
        self.logger = logging.getLogger(__name__)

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

    def run(self, state):
        """Execute modules in dependency order."""
        completed = set()

        for name in self.execution_order:
            module = self.modules[name]

            missing = [
                dependency
                for dependency in module.dependencies
                if dependency not in completed
            ]

            if missing:
                reason = "Unsuccessful dependencies: {}".format(
                    ", ".join(missing)
                )

                state.failed_modules.append(name)
                state.errors.append({
                    "module": name,
                    "error": reason
                })
                state.execution_history.append({
                    "module": name,
                    "status": "skipped"
                })

                self.logger.warning("%s: %s", name, reason)
                continue

            try:
                module.run(state)

            except Exception as error:
                state.failed_modules.append(name)
                state.errors.append({
                    "module": name,
                    "error": str(error)
                })
                state.execution_history.append({
                    "module": name,
                    "status": "failed"
                })

                self.logger.error("%s failed: %s", name, error)

            else:
                completed.add(name)
                state.modules_executed.append(name)
                state.execution_history.append({
                    "module": name,
                    "status": "success"
                })

        return state
