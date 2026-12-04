#!/usr/bin/python3
"""Common interface for reconnaissance modules."""

from abc import ABC, abstractmethod


class ModuleBase(ABC):
    """Base class inherited by every reconnaissance module."""

    @property
    @abstractmethod
    def name(self):
        """Return the unique module name."""
        raise NotImplementedError

    @property
    @abstractmethod
    def dependencies(self):
        """Return the names of required modules."""
        raise NotImplementedError

    @abstractmethod
    def run(self, state):
        """Execute the module using the shared state."""
        raise NotImplementedError
