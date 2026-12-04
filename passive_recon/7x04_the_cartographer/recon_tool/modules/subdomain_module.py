#!/usr/bin/python3
"""Hybrid subdomain discovery with wildcard filtering."""

import ipaddress
import uuid
from pathlib import Path

import dns.exception
import dns.resolver

from core.logger import get_logger
from core.module_base import ModuleBase


class SubdomainModule(ModuleBase):
    """Discover and validate subdomains."""

    name = "subdomain"
    dependencies = ("dns",)

    prefixes = ("dev", "internal", "admin", "staging")
    suffixes = ("dev", "backend", "internal", "svc")

    def __init__(self, resolver=None, reference_dir=None):
        """Initialize discovery configuration."""
        self.logger = get_logger("recon.subdomain")

        if resolver is None:
            resolver = dns.resolver.Resolver(configure=False)
            resolver.nameservers = ["127.0.0.1"]
            resolver.timeout = 2.0
            resolver.lifetime = 4.0

        self.resolver = resolver

        if reference_dir is None:
            reference_dir = (
                Path(__file__).resolve().parents[2] / "reference"
            )

        self.reference_dir = Path(reference_dir)
        self.wildcard_ips = set()
        self.discovered = {}
        self.bruteforce_discovered = set()

    def _resolve(self, state, hostname):
        """Resolve IPv4 and IPv6 addresses within scope."""
        state.scope.require(hostname, "subdomain DNS query")
        addresses = set()

        for kind in ("A", "AAAA"):
            try:
                records = self.resolver.resolve(
                    hostname, kind, search=False
                )

                for record in records:
                    addresses.add(
                        str(ipaddress.ip_address(record.address))
                    )

            except (dns.resolver.NXDOMAIN,
                    dns.resolver.NoAnswer):
                continue

            except dns.exception.DNSException as error:
                self.logger.warning(
                    "DNS failure: %s %s: %s",
                    hostname, kind, error
                )

                state.errors.append({
                    "module": self.name,
                    "target": hostname,
                    "record_type": kind,
                    "error": str(error)
                })

                return None

        return addresses

    def detect_wildcard(self, state):
        """Detect wildcard DNS using random control names."""
        domain = state.authorized_domain
        responses = []

        for _ in range(3):
            hostname = "control-{}.{}".format(
                uuid.uuid4().hex, domain
            )

            addresses = self._resolve(state, hostname)

            if addresses is None:
                raise RuntimeError(
                    "Wildcard detection incomplete"
                )

            responses.append(addresses)

        self.wildcard_ips = set().union(*responses)

        self.logger.info(
            "Wildcard IPs: %s",
            sorted(self.wildcard_ips)
        )

        state.add_domain(
            domain,
            source=self.name,
            wildcard_ips=sorted(self.wildcard_ips)
        )

        return self.wildcard_ips

    def load_wordlist(self):
        """Read the provided local wordlist."""
        path = self.reference_dir / "wordlist.txt"

        return {
            line.strip().lower()
            for line in path.read_text(
                encoding="utf-8"
            ).splitlines()
            if line.strip()
            and not line.strip().startswith("#")
        }

    def generate_candidates(self, state):
        """Generate wordlist and permutation candidates."""
        domain = state.authorized_domain
        labels = self.load_wordlist()

        known = set(state.hosts) | set(state.subdomains)

        for hostname in sorted(known):
            if not hostname.endswith("." + domain):
                continue

            label = hostname.split(".")[0]

            for prefix in self.prefixes:
                labels.add("{}-{}".format(prefix, label))

            for suffix in self.suffixes:
                labels.add("{}-{}".format(label, suffix))

        return {
            "{}.{}".format(label, domain)
            for label in labels
        }

    def parse_subfinder_output(self, state, output):
        """Parse and scope-check subfinder output."""
        candidates = set()

        for line in output.splitlines():
            hostname = state.scope.normalize(line)

            if not hostname:
                continue

            if hostname == state.authorized_domain:
                continue

            if state.scope.check(
                    hostname, "subfinder candidate"):
                candidates.add(hostname)

        return candidates

    def run_subfinder(self, state):
        """Load the supplied offline subfinder fixture."""
        path = (
            self.reference_dir
            / "subfinder"
            / "cartograph.txt"
        )

        try:
            output = path.read_text(encoding="utf-8")

        except OSError as error:
            self.logger.warning(
                "Subfinder fixture unavailable: %s", error
            )

            state.errors.append({
                "module": self.name,
                "error": str(error)
            })

            return set()

        self.logger.info(
            "Using offline subfinder fixture, not live results"
        )

        return self.parse_subfinder_output(state, output)

    def run(self, state):
        """Merge, validate and store discovery results."""
        self.discovered = {}
        self.bruteforce_discovered = set()

        self.detect_wildcard(state)

        bruteforce = self.generate_candidates(state)
        passive = self.run_subfinder(state)
        candidates = bruteforce | passive

        self.logger.info(
            "Validating %d unique candidates",
            len(candidates)
        )

        for hostname in sorted(candidates):
            if not state.scope.check(
                    hostname, "subdomain validation"):
                continue

            addresses = self._resolve(state, hostname)

            if not addresses:
                continue

            if addresses & self.wildcard_ips:
                self.logger.info(
                    "Wildcard candidate filtered: %s",
                    hostname
                )
                continue

            sources = []

            if hostname in bruteforce:
                sources.append("bruteforce")
                self.bruteforce_discovered.add(hostname)

            if hostname in passive:
                sources.append("subfinder_fixture")

            self.discovered[hostname] = sorted(addresses)

            for source in sources:
                state.add_subdomain(
                    hostname,
                    source=source,
                    ips=sorted(addresses),
                    confidence="medium"
                )

                state.add_host(
                    hostname,
                    source=source,
                    ips=sorted(addresses),
                    scope_status="in_scope"
                )

            self.logger.info(
                "Validated subdomain: %s -> %s",
                hostname, sorted(addresses)
            )

        self.logger.info(
            "Subdomain discovery completed: %d hosts",
            len(self.discovered)
        )

    def get_flags(self):
        """Return the two required task values."""
        internal = sorted(
            hostname
            for hostname in self.bruteforce_discovered
            if any(
                pattern in hostname.split(".")[0]
                for pattern in ("internal", "backend", "admin")
            )
        )

        if not internal:
            raise ValueError(
                "No internal-pattern subdomain discovered"
            )

        wildcard = (
            sorted(self.wildcard_ips)[0]
            if self.wildcard_ips
            else "no-wildcard"
        )

        return [internal[0], wildcard]
