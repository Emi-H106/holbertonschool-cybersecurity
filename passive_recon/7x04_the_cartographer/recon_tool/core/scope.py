#!/usr/bin/python3
"""Scope guard for authorized reconnaissance targets."""

import ipaddress
import re
import time

from core.logger import get_logger


class ScopeViolationError(PermissionError):
    """Raised when an out-of-scope action is attempted."""


class ScopeGuard:
    """Validate targets against the authorized scope."""

    def __init__(self, authorized_domain, state=None):
        """Initialize the scope guard."""
        self.authorized_domain = self.normalize(authorized_domain)

        if not self.valid_hostname(self.authorized_domain):
            raise ValueError("Invalid authorized domain")

        if self.parse_ip(self.authorized_domain) is not None:
            raise ValueError("Authorized domain must be a hostname")

        self.state = state
        self.allowed_ips = set()
        self.blocked_targets = []
        self.logger = get_logger("recon.scope")

    @staticmethod
    def normalize(target):
        """Normalize a hostname."""
        if not isinstance(target, str):
            return ""

        target = target.strip().lower()

        if target.endswith("."):
            target = target[:-1]

        return target

    @staticmethod
    def parse_ip(target):
        """Parse an IPv4 or IPv6 address."""
        try:
            if "%" in target:
                return None

            return ipaddress.ip_address(target)
        except (ValueError, TypeError):
            return None

    @staticmethod
    def valid_hostname(hostname):
        """Validate hostname syntax."""
        if not hostname or len(hostname) > 253:
            return False

        pattern = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"

        return all(
            re.fullmatch(pattern, label) is not None
            for label in hostname.split(".")
        )

    def is_domain_in_scope(self, hostname):
        """Check the authorized domain and its subdomains."""
        hostname = self.normalize(hostname)

        if not self.valid_hostname(hostname):
            return False

        return (
            hostname == self.authorized_domain
            or hostname.endswith("." + self.authorized_domain)
        )

    def register_resolved_ip(self, hostname, address):
        """Register an independently validated DNS address."""
        if not self.is_domain_in_scope(hostname):
            self.record_block(hostname, "IP registration")
            return False

        ip = self.parse_ip(address)

        if ip is None:
            return False

        self.allowed_ips.add(ip)

        self.logger.info(
            "Approved resolved IP: %s -> %s",
            hostname, ip
        )

        return True

    def is_in_scope(self, target):
        """Return True only for an authorized target."""
        if not isinstance(target, str):
            return False

        target = self.normalize(target)
        ip = self.parse_ip(target)

        if ip is not None:
            return ip in self.allowed_ips

        return self.is_domain_in_scope(target)

    def record_block(self, target, action):
        """Record a blocked out-of-scope target."""
        record = {
            "target": str(target),
            "action": action,
            "reason": "out of scope"
        }

        if record not in self.blocked_targets:
            self.blocked_targets.append(record)

        if self.state is not None:
            blocked = self.state.blocked_out_of_scope

            if record not in blocked:
                blocked.append(record)

        self.logger.warning(
            "Blocked out-of-scope action: %s -> %s",
            action, target
        )

    def check(self, target, action="scope check"):
        """Check a target and log the scope decision."""
        if self.is_in_scope(target):
            self.logger.info(
                "Scope allowed: %s -> %s",
                action, target
            )
            return True

        self.record_block(target, action)
        return False

    def check_dns_name(self, target):
        """Validate a DNS query name, including service labels."""
        name = self.normalize(target)
        pattern = r"_?[a-z0-9](?:[a-z0-9-]*[a-z0-9])?"

        valid = (
            bool(name)
            and len(name) <= 253
            and all(
                len(label) <= 63
                and re.fullmatch(pattern, label) is not None
                for label in name.split(".")
            )
        )

        if valid and (
            name == self.authorized_domain
            or name.endswith("." + self.authorized_domain)
        ):
            self.logger.info("DNS query allowed: %s", name)
            return True

        self.record_block(target, "DNS query")
        return False

    def require_dns_name(self, target):
        """Reject an unauthorized DNS query."""
        if not self.check_dns_name(target):
            raise ScopeViolationError(
                "Out-of-scope DNS name: {}".format(target)
            )

    def require(self, target, action="network action"):
        """Reject an unauthorized target before execution."""
        if not self.check(target, action):
            raise ScopeViolationError(
                "Out-of-scope target: {}".format(target)
            )

    def execute(self, target, operation, *args, **kwargs):
        """Execute an operation only after scope validation."""
        self.require(target, "guarded operation")

        return operation(target, *args, **kwargs)

    def rate_limit(self):
        """Limit HTTP requests to two per second."""
        interval = 0.5
        now = time.monotonic()
        previous = getattr(self, "_last_request", 0.0)

        delay = interval - (now - previous)

        if delay > 0:
            time.sleep(delay)

        self._last_request = time.monotonic()
