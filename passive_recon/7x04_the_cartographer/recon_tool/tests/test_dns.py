#!/usr/bin/python3
"""Test DNS parsing and scope enforcement without networking."""

import dns.rdata
import dns.rdataclass
import dns.rdatatype
import dns.resolver

from core.orchestrator import Orchestrator
from core.scope import ScopeGuard
from core.state import State
from modules.dns_module import DNSModule


class FakeResolver:
    """Return deterministic DNS records for testing."""

    def __init__(self):
        """Initialize simulated DNS responses."""
        self.calls = []

        self.records = {
            ("cartograph.example", "A"): [
                "192.0.2.10"
            ],
            ("cartograph.example", "AAAA"): [
                "2001:db8::10"
            ],
            ("cartograph.example", "NS"): [
                "ns1.cartograph.example."
            ],
            ("cartograph.example", "SOA"): [
                "ns1.cartograph.example. "
                "admin.cartograph.example. "
                "1 3600 1800 86400 300"
            ],
            ("cartograph.example", "MX"): [
                "10 mail.cartograph.example."
            ],
            ("cartograph.example", "TXT"): [
                '"v=spf1 include:_spf.cartograph.example -all"'
            ],
            ("cartograph.example", "CAA"): [
                '0 issue "example-ca.test"'
            ],
            ("_dmarc.cartograph.example", "TXT"): [
                '"v=DMARC1; p=reject"'
            ],
            ("_ldap._tcp.cartograph.example", "SRV"): [
                "10 5 389 ldap.cartograph.example."
            ]
        }

    def resolve(self, hostname, record_type, search=False):
        """Simulate a DNS resolver response."""
        self.calls.append((hostname, record_type))

        values = self.records.get(
            (hostname, record_type)
        )

        if values is None:
            raise dns.resolver.NoAnswer()

        return [
            dns.rdata.from_text(
                dns.rdataclass.IN,
                dns.rdatatype.from_text(record_type),
                value
            )
            for value in values
        ]


def test_dns_module():
    """Verify DNS parsing through the orchestrator."""
    state = State("cartograph.example")
    resolver = FakeResolver()
    module = DNSModule(resolver)

    orchestrator = Orchestrator([module])
    orchestrator.run(state)

    assert state.modules_executed == ["dns"]
    assert not state.failed_modules

    flags = module.get_flags()

    assert flags[0] == "ns1.cartograph.example"
    assert flags[1] == "include:_spf.cartograph.example"

    assert flags[2] == (
        "_ldap._tcp.cartograph.example "
        "-> 10 5 389 ldap.cartograph.example"
    )

    domain = state.domains["cartograph.example"]

    assert domain["dmarc"][0]["p"] == "reject"

    host = state.hosts["cartograph.example"]

    assert "192.0.2.10" in host["ips"]
    assert "2001:db8::10" in host["ips"]

    assert "mail.cartograph.example" in state.hosts
    assert "ldap.cartograph.example" in state.hosts

    kinds = {
        record["type"]
        for record in domain["dns_records"]
    }

    assert kinds == {
        "A", "AAAA", "MX", "TXT",
        "NS", "SOA", "CAA", "SRV"
    }


def test_dns_scope():
    """Verify DNS service labels and scope restrictions."""
    scope = ScopeGuard("cartograph.example")

    assert scope.check_dns_name(
        "_dmarc.cartograph.example"
    )

    assert scope.check_dns_name(
        "_ldap._tcp.cartograph.example"
    )

    assert not scope.check_dns_name(
        "_ldap._tcp.external.example"
    )

    assert not scope.check_dns_name(
        "cartograph.example.attacker.test"
    )

    assert not scope.check(
        "_ldap._tcp.cartograph.example"
    )


if __name__ == "__main__":
    test_dns_module()
    test_dns_scope()

    print("dns-tests-passed")
