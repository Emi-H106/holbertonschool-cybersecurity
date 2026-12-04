#!/usr/bin/python3
"""Tests for TLS certificate fingerprinting."""

from datetime import datetime, timezone
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from core.scope import ScopeGuard
from core.state import State
from modules.tls_module import TLSModule


def make_state():
    """Create an authorized test state."""
    state = State("cartograph.example")

    state.scope = ScopeGuard(
        state.authorized_domain, state
    )

    hostname = "portal.cartograph.example"
    address = "127.40.0.20"

    state.scope.register_resolved_ip(
        hostname, address
    )

    state.add_host(hostname, ip=address)

    state.add_service(
        hostname,
        443,
        source="portscan",
        status="open",
        service="https",
        ip=address
    )

    return state


def make_certificate(self_signed=False):
    """Generate an offline certificate fixture."""
    key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048
    )

    subject = x509.Name([
        x509.NameAttribute(
            NameOID.COMMON_NAME,
            "portal.cartograph.example"
        )
    ])

    issuer = subject

    if not self_signed:
        issuer = x509.Name([
            x509.NameAttribute(
                NameOID.COMMON_NAME,
                "Example Test CA"
            )
        ])

    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(12345)
        .not_valid_before(
            datetime(2024, 1, 1, tzinfo=timezone.utc)
        )
        .not_valid_after(
            datetime(2027, 1, 1, tzinfo=timezone.utc)
        )
        .add_extension(
            x509.SubjectAlternativeName([
                x509.DNSName(
                    "portal.cartograph.example"
                ),
                x509.DNSName(
                    "internal-mgmt.cartograph.example"
                ),
                x509.DNSName("external.example")
            ]),
            critical=False
        )
        .sign(key, hashes.SHA256())
    )

    return cert.public_bytes(
        serialization.Encoding.DER
    )


def test_certificate_parsing():
    """Extract certificate metadata."""
    module = TLSModule()

    data = module.parse_certificate(
        make_certificate()
    )

    assert "internal-mgmt.cartograph.example" in data["san"]
    assert data["signature_hash"] == "sha256"
    assert data["not_after"].startswith("2027-01-01")
    assert not data["self_signed"]
    assert not data["trust_verified"]


def test_self_signed():
    """Detect matching subject and issuer."""
    module = TLSModule()

    data = module.parse_certificate(
        make_certificate(self_signed=True)
    )

    assert data["self_signed"]


def test_san_scope():
    """Record external SANs without connecting."""
    state = make_state()
    module = TLSModule()

    result = module.inspect_san(
        state,
        [
            "internal-mgmt.cartograph.example",
            "external.example",
            "*.cartograph.example"
        ],
        []
    )

    assert result["in_scope_san"] == [
        "internal-mgmt.cartograph.example"
    ]

    assert result["out_of_scope_san"] == [
        "external.example"
    ]

    assert result["wildcard_san"] == [
        "*.cartograph.example"
    ]

    assert state.blocked_out_of_scope


def test_tls_service_selection():
    """Identify TLS-bearing endpoints."""
    state = make_state()
    module = TLSModule()

    state.add_service(
        "portal.cartograph.example",
        80,
        status="open",
        service="http"
    )

    services = module.get_tls_services(state)

    assert len(services) == 1

    assert (
        "portal.cartograph.example", 443
    ) in services


def test_blocked_connection():
    """Prevent connections to external hostnames."""
    state = make_state()
    module = TLSModule()

    with patch(
        "modules.tls_module.socket.create_connection"
    ) as connection:

        result = module.handshake(
            state,
            "external.example",
            443,
            "192.0.2.10"
        )

        assert result is None
        connection.assert_not_called()


def test_timeout():
    """Handle TLS timeouts gracefully."""
    state = make_state()
    module = TLSModule()

    with patch.object(
        module,
        "handshake",
        side_effect=TimeoutError("Simulated timeout")
    ):
        module.run(state)

    assert state.errors
    assert module.incomplete


def test_state_integration():
    """Save parsed certificate data in shared state."""
    state = make_state()
    module = TLSModule()

    response = {
        "certificate": make_certificate(),
        "protocol": "TLSv1.3",
        "cipher": (
            "TLS_AES_256_GCM_SHA384",
            "TLSv1.3",
            256
        )
    }

    with patch.object(
        module,
        "handshake",
        return_value=response
    ):
        module.run(state)

    key = ("portal.cartograph.example", 443)

    assert key in state.certificates

    assert state.certificates[key]["protocol"] == (
        "TLSv1.3"
    )

    assert module.get_flags() == [
        "internal-mgmt.cartograph.example",
        "no-self-signed"
    ]
