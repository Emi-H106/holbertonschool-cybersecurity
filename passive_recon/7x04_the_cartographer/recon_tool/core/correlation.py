#!/usr/bin/python3
"""Correlate and enrich reconnaissance asset records."""

import ipaddress

from copy import deepcopy

from core.logger import get_logger


class CorrelationEngine:
    """Merge cross-module findings into enriched assets."""

    def __init__(self):
        """Initialize the correlation engine."""
        self.logger = get_logger("recon.correlation")
        self.assets = {}
        self.ip_index = {}

    @staticmethod
    def normalize(value):
        """Normalize an asset identifier."""
        return value.strip().lower().rstrip(".")

    @staticmethod
    def parse_ip(value):
        """Return a normalized IP address."""
        try:
            return str(ipaddress.ip_address(value))
        except (ValueError, TypeError):
            return None

    @staticmethod
    def append_unique(collection, value):
        """Append a value without creating duplicates."""
        if value not in collection:
            collection.append(deepcopy(value))

    def is_in_scope(self, state, hostname):
        """Check the authorized domain boundary."""
        domain = state.authorized_domain

        return bool(domain) and (
            hostname == domain
            or hostname.endswith("." + domain)
        )

    def create_asset(self, hostname):
        """Create a schema-compatible asset record."""
        return {
            "id": hostname,
            "hostnames": [hostname],
            "ips": [],
            "ports": [],
            "services": [],
            "technologies": [],
            "tls": None,
            "dns_records": [],
            "disclosures": [],
            "confidence": "unknown",
            "evidence_sources": [],
            "scope_status": "in_scope",
            "priority": None,
            "related_assets": {
                "shared_ip": [],
                "certificate_san": []
            },
            "errors": [],
            "partial": False
        }

    def get_asset(self, state, hostname):
        """Retrieve or create an authorized asset."""
        hostname = self.normalize(hostname)

        if not self.is_in_scope(state, hostname):
            return None

        if hostname not in self.assets:
            self.assets[hostname] = self.create_asset(
                hostname
            )

        return self.assets[hostname]

    def merge_evidence(self, asset, record):
        """Preserve evidence sources and confidence."""
        for source in record.get("evidence_sources", []):
            self.append_unique(
                asset["evidence_sources"], source
            )

        levels = {
            "unknown": 0,
            "low": 1,
            "suspected": 1,
            "declared": 2,
            "medium": 2,
            "high": 3,
            "confirmed": 3
        }

        incoming = record.get("confidence", "unknown")
        current = asset["confidence"]

        if levels.get(incoming, 0) > levels.get(current, 0):
            asset["confidence"] = incoming

        if record.get("conflicts"):
            asset.setdefault("conflicts", [])

            self.append_unique(
                asset["conflicts"],
                record["conflicts"]
            )

    def merge_ips(self, asset, record):
        """Merge resolved IP addresses."""
        addresses = list(record.get("ips", []))

        if record.get("ip"):
            addresses.append(record["ip"])

        for address in addresses:
            address = self.parse_ip(address)

            if address:
                self.append_unique(
                    asset["ips"], address
                )

    def collect_domains(self, state):
        """Correlate DNS domain records."""
        for hostname, record in sorted(
                state.domains.items()):

            asset = self.get_asset(state, hostname)

            if asset is None:
                continue

            self.merge_evidence(asset, record)

            for dns_record in record.get(
                    "dns_records", []):

                name = dns_record.get("name", hostname)
                name = self.normalize(name)

                target = self.get_asset(state, name)

                if target is None:
                    continue

                self.append_unique(
                    target["dns_records"],
                    dns_record
                )

                self.merge_evidence(target, record)

                if dns_record.get("type") in (
                        "A", "AAAA"):

                    address = self.parse_ip(
                        dns_record.get("value")
                    )

                    if address:
                        self.append_unique(
                            target["ips"], address
                        )

    def collect_hosts(self, state):
        """Merge host and subdomain findings."""
        collections = (
            state.hosts,
            state.subdomains
        )

        for collection in collections:
            for hostname, record in sorted(
                    collection.items()):

                asset = self.get_asset(
                    state, hostname
                )

                if asset is None:
                    continue

                self.merge_ips(asset, record)
                self.merge_evidence(asset, record)

                for disclosure in record.get(
                        "disclosures", []):

                    self.append_unique(
                        asset["disclosures"],
                        disclosure
                    )

    def build_ip_index(self):
        """Index resolved IPs without merging virtual hosts."""
        self.ip_index = {}

        for hostname, asset in self.assets.items():
            for address in asset["ips"]:
                names = self.ip_index.setdefault(
                    address, set()
                )

                names.add(hostname)

    def resolve_asset(self, state, hostname, record):
        """Correlate by hostname or unambiguous resolved IP."""
        hostname = self.normalize(hostname)
        address = self.parse_ip(hostname)

        if address:
            candidates = self.ip_index.get(
                address, set()
            )

            if len(candidates) == 1:
                name = next(iter(candidates))
                return self.assets[name]

            if len(candidates) > 1:
                self.logger.warning(
                    "Ambiguous shared IP: %s", address
                )

            return None

        return self.get_asset(state, hostname)

    def collect_services(self, state):
        """Attach port and service findings."""
        for key, record in sorted(
                state.services.items()):

            hostname, port, protocol = key

            asset = self.resolve_asset(
                state, hostname, record
            )

            if asset is None:
                continue

            self.merge_ips(asset, record)
            self.merge_evidence(asset, record)

            self.append_unique(
                asset["services"], record
            )

            if record.get("status") == "open":
                self.append_unique(
                    asset["ports"], port
                )

    def collect_technologies(self, state):
        """Attach HTTP and framework fingerprints."""
        for key, record in sorted(
                state.technologies.items()):

            hostname, technology = key

            asset = self.resolve_asset(
                state, hostname, record
            )

            if asset is None:
                continue

            self.merge_evidence(asset, record)

            self.append_unique(
                asset["technologies"], record
            )

    def collect_certificates(self, state):
        """Attach TLS certificates and SAN relationships."""
        for key, record in sorted(
                state.certificates.items()):

            hostname, port = key

            asset = self.resolve_asset(
                state, hostname, record
            )

            if asset is None:
                continue

            self.merge_ips(asset, record)
            self.merge_evidence(asset, record)

            if asset["tls"] is None:
                asset["tls"] = {
                    "certificates": [],
                    "san": [],
                    "out_of_scope_san": []
                }

            tls = asset["tls"]

            self.append_unique(
                tls["certificates"], record
            )

            for name in record.get("san", []):
                name = self.normalize(name)

                self.append_unique(
                    tls["san"], name
                )

                base = name[2:] if name.startswith(
                    "*.") else name

                if not self.is_in_scope(state, base):
                    self.append_unique(
                        tls["out_of_scope_san"], name
                    )
                    continue

                if (
                    name in self.assets
                    and name != asset["id"]
                ):
                    self.append_unique(
                        asset["related_assets"][
                            "certificate_san"
                        ],
                        name
                    )

    def correlate_shared_ips(self):
        """Record relationships between shared-IP assets."""
        self.build_ip_index()

        for names in self.ip_index.values():
            if len(names) < 2:
                continue

            for hostname in sorted(names):
                asset = self.assets[hostname]

                for other in sorted(names - {hostname}):
                    self.append_unique(
                        asset["related_assets"]["shared_ip"],
                        other
                    )

    def collect_errors(self, state):
        """Preserve asset-specific errors and partial status."""
        for asset in self.assets.values():
            if state.failed_modules:
                asset["partial"] = True

            for error in state.errors:
                target = str(error.get("target", ""))

                identifiers = (
                    asset["hostnames"] + asset["ips"]
                )

                for identifier in identifiers:
                    if (
                        target == identifier
                        or target.startswith(
                            identifier + ":")
                        or target.startswith(
                            "http://" + identifier + "/")
                        or target.startswith(
                            "https://" + identifier + "/")
                    ):
                        self.append_unique(
                            asset["errors"], error
                        )

                        asset["partial"] = True
                        break

    def correlate(self, state):
        """Produce one enriched record per canonical asset."""
        self.assets = {}
        self.ip_index = {}

        self.collect_domains(state)
        self.collect_hosts(state)

        self.build_ip_index()

        self.collect_services(state)
        self.collect_technologies(state)
        self.collect_certificates(state)

        self.correlate_shared_ips()
        self.collect_errors(state)

        result = []

        for hostname in sorted(self.assets):
            asset = self.assets[hostname]

            asset["ips"].sort()
            asset["ports"].sort()
            asset["evidence_sources"].sort()

            result.append(deepcopy(asset))

        self.logger.info(
            "Correlation completed: %d enriched assets",
            len(result)
        )

        return result
