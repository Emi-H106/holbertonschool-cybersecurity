#!/usr/bin/python3
"""DNS reconnaissance module using dnspython."""

import dns.exception
import dns.resolver

from core.logger import get_logger
from core.module_base import ModuleBase


class DNSModule(ModuleBase):
    """Enumerate DNS records for the authorized domain."""

    name = "dns"
    dependencies = ()

    record_types = (
        "A", "AAAA", "MX", "TXT", "NS", "SOA", "CAA"
    )

    srv_labels = (
        "_ldap._tcp",
        "_kerberos._tcp",
        "_kerberos._udp",
        "_sip._tcp",
        "_sip._udp",
        "_sips._tcp",
        "_xmpp-server._tcp",
        "_xmpp-client._tcp",
        "_autodiscover._tcp",
        "_submission._tcp",
        "_imaps._tcp",
        "_pop3s._tcp",
        "_caldav._tcp",
        "_carddav._tcp",
        "_https._tcp",
        "_http._tcp"
    )

    def __init__(self, resolver=None):
        """Initialize the authorized lab DNS resolver."""
        self.logger = get_logger("recon.dns")

        if resolver is None:
            resolver = dns.resolver.Resolver(configure=False)
            resolver.nameservers = ["127.0.0.1"]
            resolver.timeout = 2.0
            resolver.lifetime = 4.0

        self.resolver = resolver
        self.primary_nameserver = None
        self.spf_includes = []
        self.srv_records = []

    def _query(self, state, hostname, record_type):
        """Perform a bounded, scope-checked DNS query."""
        state.scope.require_dns_name(hostname)

        self.logger.info(
            "Querying %s %s", hostname, record_type
        )

        try:
            answer = self.resolver.resolve(
                hostname,
                record_type,
                search=False
            )

            return list(answer)

        except (dns.resolver.NXDOMAIN,
                dns.resolver.NoAnswer):
            self.logger.info(
                "No %s record for %s",
                record_type, hostname
            )

        except dns.exception.DNSException as error:
            self.logger.warning(
                "DNS query failed: %s %s: %s",
                hostname, record_type, error
            )

            state.errors.append({
                "module": self.name,
                "target": hostname,
                "record_type": record_type,
                "error": str(error)
            })

        return []

    @staticmethod
    def _name(value):
        """Normalize a DNS name returned by the resolver."""
        return str(value).lower().rstrip(".")

    @staticmethod
    def _txt(record):
        """Combine the character strings of a TXT record."""
        return b"".join(record.strings).decode(
            "utf-8", errors="replace"
        )

    def _save_record(self, state, hostname, kind, value):
        """Store DNS evidence through the shared state."""
        state.add_domain(
            state.authorized_domain,
            source=self.name,
            dns_records=[{
                "name": hostname,
                "type": kind,
                "value": value
            }]
        )

    def _save_hostname(self, state, hostname):
        """Store an in-scope hostname as an asset candidate."""
        if not hostname:
            return

        if not state.scope.check(hostname, "DNS discovery"):
            return

        state.add_host(
            hostname,
            source=self.name,
            scope_status="in_scope"
        )

        if hostname != state.authorized_domain:
            state.add_subdomain(
                hostname,
                source=self.name
            )

    def _parse_txt(self, state, hostname, record):
        """Extract SPF and DMARC policy information."""
        text = self._txt(record)

        self._save_record(state, hostname, "TXT", text)

        tokens = text.split()

        if tokens and tokens[0].lower() == "v=spf1":
            includes = []

            for token in tokens[1:]:
                directive = token.lstrip("+-~?")

                if directive.lower().startswith("include:"):
                    if directive not in includes:
                        includes.append(directive)

                    if directive not in self.spf_includes:
                        self.spf_includes.append(directive)

            state.add_domain(
                state.authorized_domain,
                source=self.name,
                spf=[{
                    "policy": text,
                    "includes": includes
                }]
            )

        elif text.lower().startswith("v=dmarc1"):
            policy = {}

            for item in text.split(";"):
                key, separator, value = item.partition("=")

                if separator:
                    policy[key.strip().lower()] = value.strip()

            state.add_domain(
                state.authorized_domain,
                source=self.name,
                dmarc=[policy]
            )

    def _parse_record(self, state, hostname, kind, record):
        """Parse and store a DNS record."""

        if kind in ("A", "AAAA"):
            address = record.address

            self._save_record(
                state, hostname, kind, address
            )

            state.add_host(
                hostname,
                address,
                source=self.name,
                scope_status="in_scope"
            )

        elif kind == "MX":
            exchange = self._name(record.exchange)

            value = {
                "priority": record.preference,
                "exchange": exchange
            }

            self._save_record(state, hostname, kind, value)
            self._save_hostname(state, exchange)

        elif kind == "NS":
            nameserver = self._name(record.target)

            self._save_record(
                state, hostname, kind, nameserver
            )

            self._save_hostname(state, nameserver)

        elif kind == "SOA":
            self.primary_nameserver = self._name(record.mname)

            value = {
                "mname": self.primary_nameserver,
                "rname": self._name(record.rname),
                "serial": record.serial,
                "refresh": record.refresh,
                "retry": record.retry,
                "expire": record.expire,
                "minimum": record.minimum
            }

            self._save_record(state, hostname, kind, value)
            self._save_hostname(state, self.primary_nameserver)

        elif kind == "TXT":
            self._parse_txt(state, hostname, record)

        elif kind == "CAA":
            value = {
                "flags": record.flags,
                "tag": record.tag.decode(
                    "utf-8", errors="replace"
                ),
                "value": record.value.decode(
                    "utf-8", errors="replace"
                )
            }

            self._save_record(state, hostname, kind, value)

        elif kind == "SRV":
            target = self._name(record.target)

            value = {
                "priority": record.priority,
                "weight": record.weight,
                "port": record.port,
                "target": target
            }

            self._save_record(state, hostname, kind, value)
            self._save_hostname(state, target)

            if target:
                line = "{} -> {} {} {} {}".format(
                    hostname,
                    record.priority,
                    record.weight,
                    record.port,
                    target
                )

                if line not in self.srv_records:
                    self.srv_records.append(line)

    def _resolve(self, state, hostname, kind):
        """Query and parse all records of one type."""
        records = self._query(state, hostname, kind)

        for record in records:
            self._parse_record(
                state, hostname, kind, record
            )

    def run(self, state):
        """Enumerate the authorized domain's DNS records."""
        domain = state.authorized_domain

        self.primary_nameserver = None
        self.spf_includes = []
        self.srv_records = []

        state.add_domain(domain, source=self.name)

        for kind in self.record_types:
            self._resolve(state, domain, kind)

        self._resolve(
            state, "_dmarc." + domain, "TXT"
        )

        for label in self.srv_labels:
            hostname = "{}.{}".format(label, domain)
            self._resolve(state, hostname, "SRV")

        self.logger.info("DNS enumeration completed")

    def get_flags(self):
        """Return the three DNS task values."""
        if not self.primary_nameserver:
            raise ValueError("Primary nameserver not found")

        if not self.spf_includes:
            raise ValueError("SPF include not found")

        if not self.srv_records:
            raise ValueError("SRV record not found")

        return [
            self.primary_nameserver,
            self.spf_includes[0],
            sorted(self.srv_records)[0]
        ]
