#!/usr/bin/python3
"""Shared reconnaissance state with deduplication."""

from copy import deepcopy


class State:
    """Store and merge findings from reconnaissance modules."""

    def __init__(self, authorized_domain=""):
        """Initialize the shared state."""
        self.authorized_domain = self.normalize(authorized_domain)
        self.domains = {}
        self.subdomains = {}
        self.hosts = {}
        self.services = {}
        self.certificates = {}
        self.technologies = {}

        self.modules_executed = []
        self.failed_modules = []
        self.blocked_out_of_scope = []
        self.errors = []
        self.execution_history = []

    @staticmethod
    def normalize(value):
        """Normalize a domain or hostname."""
        return value.strip().lower().rstrip(".")

    @classmethod
    def _merge(cls, existing, incoming):
        """Merge findings without losing existing information."""
        for key, value in incoming.items():
            if key not in existing or existing[key] is None:
                existing[key] = deepcopy(value)
            elif isinstance(existing[key], list):
                values = value if isinstance(value, list) else [value]
                for item in values:
                    if item not in existing[key]:
                        existing[key].append(deepcopy(item))
            elif isinstance(existing[key], dict):
                if isinstance(value, dict):
                    cls._merge(existing[key], value)
            elif existing[key] != value:
                conflicts = existing.setdefault("conflicts", {})
                values = conflicts.setdefault(key, [existing[key]])
                if value not in values:
                    values.append(deepcopy(value))

        return existing

    def _store(self, collection, key, data, source=None):
        """Insert or merge a finding using its unique key."""
        record = collection.setdefault(key, {})
        self._merge(record, data)

        if source:
            sources = record.setdefault("evidence_sources", [])
            if source not in sources:
                sources.append(source)

        return record

    def add_domain(self, domain, source=None, **data):
        """Store a domain finding."""
        domain = self.normalize(domain)
        data["domain"] = domain
        return self._store(self.domains, domain, data, source)

    def add_subdomain(self, hostname, source=None, **data):
        """Store a subdomain finding."""
        hostname = self.normalize(hostname)
        data["hostname"] = hostname
        return self._store(self.subdomains, hostname, data, source)

    def add_host(self, hostname, ip=None, source=None, **data):
        """Store or enrich a host finding."""
        hostname = self.normalize(hostname)
        data["id"] = hostname
        data["hostnames"] = [hostname]
        data.setdefault("ips", [])

        if ip and ip not in data["ips"]:
            data["ips"].append(ip)

        return self._store(self.hosts, hostname, data, source)

    def add_service(self, hostname, port, protocol="tcp",
                    source=None, **data):
        """Store a service using host, port and protocol."""
        hostname = self.normalize(hostname)
        port = int(port)
        protocol = protocol.lower()
        key = (hostname, port, protocol)

        data.update({
            "hostname": hostname,
            "port": port,
            "protocol": protocol
        })

        return self._store(self.services, key, data, source)

    def add_certificate(self, hostname, port=443,
                        source=None, **data):
        """Store a certificate associated with an endpoint."""
        hostname = self.normalize(hostname)
        port = int(port)
        key = (hostname, port)

        data.update({
            "hostname": hostname,
            "port": port
        })

        return self._store(self.certificates, key, data, source)

    def add_technology(self, hostname, technology,
                       source=None, **data):
        """Store a technology associated with a host."""
        hostname = self.normalize(hostname)
        technology = technology.strip().lower()
        key = (hostname, technology)

        data.update({
            "hostname": hostname,
            "technology": technology
        })

        return self._store(self.technologies, key, data, source)
