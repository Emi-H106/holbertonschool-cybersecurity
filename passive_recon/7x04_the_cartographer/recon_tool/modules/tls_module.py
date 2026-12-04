#!/usr/bin/python3
"""TLS and X.509 certificate fingerprinting."""

import socket
import ssl

from cryptography import x509
from cryptography.hazmat.primitives import hashes

from core.logger import get_logger
from core.module_base import ModuleBase


class TLSModule(ModuleBase):
    """Inspect TLS services discovered by portscan."""

    name = "tls"
    dependencies = ("portscan",)

    timeout = 5
    tls_ports = {
        443, 465, 636, 853, 993, 995, 8443, 9443
    }

    def __init__(self):
        """Initialize TLS inspection."""
        self.logger = get_logger("recon.tls")
        self.findings = []
        self.incomplete = False

    def record_error(self, state, target, error):
        """Record TLS errors without stopping the pipeline."""
        self.incomplete = True

        self.logger.warning(
            "%s: %s", target, error
        )

        state.errors.append({
            "module": self.name,
            "target": target,
            "error": str(error)
        })

    def get_tls_services(self, state):
        """Identify TLS candidates from discovered services."""
        services = {}

        for key, record in state.services.items():
            hostname, port, protocol = key

            if protocol != "tcp":
                continue

            if record.get("status") != "open":
                continue

            service = record.get("service", "").lower()
            tunnel = record.get("tunnel", "").lower()

            if (
                port in self.tls_ports
                or tunnel == "ssl"
                or tunnel == "tls"
                or "https" in service
                or "ssl" in service
                or "tls" in service
            ):
                services[(hostname, port)] = record

        return services

    def create_context(self, version=None):
        """Create a context for certificate inspection."""
        context = ssl.SSLContext(
            ssl.PROTOCOL_TLS_CLIENT
        )

        # Inspection only: do not treat the peer as trusted.
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE

        if version is not None:
            context.minimum_version = version
            context.maximum_version = version

        return context

    def handshake(self, state, hostname, port,
                  address, version=None):
        """Perform a bounded TLS handshake."""
        if not state.scope.check(
                hostname, "TLS hostname"):
            return None

        if not state.scope.check(
                address, "TLS endpoint"):
            return None

        record = state.services.get(
            (hostname, port, "tcp"), {}
        )

        if (
            record.get("status") != "open"
            or record.get("ip") != address
        ):
            state.scope.record_block(
                "{}:{}".format(hostname, port),
                "undiscovered TLS endpoint"
            )
            return None

        context = self.create_context(version)

        state.scope.rate_limit()

        with socket.create_connection(
                (address, port),
                timeout=self.timeout) as raw:

            with context.wrap_socket(
                    raw,
                    server_hostname=hostname) as tls:

                return {
                    "certificate": tls.getpeercert(
                        binary_form=True
                    ),
                    "protocol": tls.version(),
                    "cipher": tls.cipher()
                }

    def parse_certificate(self, certificate):
        """Extract structured X.509 certificate fields."""
        cert = x509.load_der_x509_certificate(
            certificate
        )

        san = []
        san_ips = []

        try:
            extension = cert.extensions.get_extension_for_class(
                x509.SubjectAlternativeName
            )

            san = extension.value.get_values_for_type(
                x509.DNSName
            )

            san_ips = [
                str(address)
                for address in
                extension.value.get_values_for_type(
                    x509.IPAddress
                )
            ]

        except x509.ExtensionNotFound:
            pass

        signature = cert.signature_algorithm_oid

        try:
            hash_algorithm = (
                cert.signature_hash_algorithm
            )

            hash_name = (
                hash_algorithm.name
                if hash_algorithm else None
            )

        except Exception:
            hash_name = None

        return {
            "subject": cert.subject.rfc4514_string(),
            "issuer": cert.issuer.rfc4514_string(),
            "san": sorted(set(san)),
            "san_ips": sorted(set(san_ips)),
            "not_before": (
                cert.not_valid_before_utc.isoformat()
            ),
            "not_after": (
                cert.not_valid_after_utc.isoformat()
            ),
            "expiry": (
                cert.not_valid_after_utc.isoformat()
            ),
            "signature_algorithm": (
                signature.dotted_string
            ),
            "signature_hash": hash_name,
            "serial_number": str(cert.serial_number),
            "sha256": cert.fingerprint(
                hashes.SHA256()
            ).hex(),
            "self_signed": cert.subject == cert.issuer,
            "self_signed_method": "subject_equals_issuer",
            "trust_verified": False
        }

    def inspect_san(self, state, names, addresses):
        """Record SAN scope without probing new names."""
        in_scope = []
        out_of_scope = []
        wildcards = []

        for name in names:
            if name.startswith("*."):
                base = name[2:]

                if state.scope.is_domain_in_scope(base):
                    wildcards.append(name)
                else:
                    state.scope.record_block(
                        name, "certificate wildcard SAN"
                    )
                    out_of_scope.append(name)

                continue

            if state.scope.check(
                    name, "certificate SAN reference"):
                in_scope.append(name)

                if name != state.authorized_domain:
                    state.add_subdomain(
                        name,
                        source=self.name,
                        confidence="suspected",
                        evidence=["certificate SAN"]
                    )

            else:
                out_of_scope.append(name)

        for address in addresses:
            if not state.scope.check(
                    address, "certificate IP SAN"):
                out_of_scope.append(address)

        return {
            "in_scope_san": in_scope,
            "out_of_scope_san": out_of_scope,
            "wildcard_san": wildcards
        }

    def inspect_protocols(self, state, hostname,
                          port, address, initial):
        """Check modern TLS protocol compatibility."""
        supported = {initial}
        unconfirmed = []

        versions = (
            ssl.TLSVersion.TLSv1_2,
            ssl.TLSVersion.TLSv1_3
        )

        for version in versions:
            label = {
                ssl.TLSVersion.TLSv1_2: "TLSv1.2",
                ssl.TLSVersion.TLSv1_3: "TLSv1.3"
            }[version]

            if label in supported:
                continue

            try:
                result = self.handshake(
                    state, hostname, port,
                    address, version
                )

                if result and result["protocol"]:
                    supported.add(result["protocol"])
                else:
                    unconfirmed.append(label)

            except (OSError, ValueError) as error:
                unconfirmed.append(label)

                self.logger.info(
                    "%s:%s %s not confirmed: %s",
                    hostname, port, label, error
                )

        return {
            "supported_protocols": sorted(supported),
            "unconfirmed_protocols": unconfirmed
        }

    def inspect_endpoint(self, state, hostname,
                         port, record):
        """Inspect one authorized TLS endpoint."""
        address = record.get("ip")

        target = "{}:{}".format(hostname, port)

        if not address:
            self.record_error(
                state, target, "Missing endpoint IP"
            )
            return

        try:
            result = self.handshake(
                state, hostname, port, address
            )

            if result is None:
                self.record_error(
                    state, target, "Handshake blocked"
                )
                return

            if not result["certificate"]:
                self.record_error(
                    state, target, "No peer certificate"
                )
                return

            data = self.parse_certificate(
                result["certificate"]
            )

            data.update(
                self.inspect_san(
                    state,
                    data["san"],
                    data["san_ips"]
                )
            )

            cipher = result["cipher"]

            data["protocol"] = result["protocol"]
            data["cipher"] = cipher[0] if cipher else ""
            data["cipher_bits"] = (
                cipher[2] if cipher else None
            )

            data.update(
                self.inspect_protocols(
                    state,
                    hostname,
                    port,
                    address,
                    result["protocol"]
                )
            )

            data["ip"] = address
            data["confidence"] = "high"
            data["evidence"] = "TLS handshake and X.509"

            state.add_certificate(
                hostname,
                port,
                source=self.name,
                **data
            )

            finding = dict(data)
            finding["hostname"] = hostname
            finding["port"] = port

            self.findings.append(finding)

            self.logger.info(
                "TLS certificate: %s %s %s self_signed=%s",
                target,
                data["protocol"],
                data["cipher"],
                data["self_signed"]
            )

            for name in data["san"]:
                self.logger.info(
                    "Certificate SAN: %s -> %s",
                    target, name
                )

        except (OSError, ValueError) as error:
            self.record_error(state, target, error)

    def run(self, state):
        """Inspect discovered TLS-bearing services."""
        self.findings = []
        self.incomplete = False

        services = self.get_tls_services(state)

        self.logger.info(
            "Inspecting %d TLS candidates",
            len(services)
        )

        for endpoint, record in sorted(services.items()):
            hostname, port = endpoint

            self.inspect_endpoint(
                state, hostname, port, record
            )

    def get_flags(self):
        """Return internal SAN and self-signed endpoint."""
        internal = set()
        self_signed = set()

        for finding in self.findings:
            hostname = finding["hostname"]

            if hostname.split(".")[0] == "portal":
                for name in finding["in_scope_san"]:
                    label = name.split(".")[0]

                    if any(
                        marker in label
                        for marker in (
                            "internal", "mgmt",
                            "admin", "backend"
                        )
                    ):
                        internal.add(name)

            if finding["self_signed"]:
                self_signed.add(
                    "{}:{}".format(
                        hostname, finding["port"]
                    )
                )

        if not internal:
            raise ValueError(
                "No internal portal SAN found"
            )

        if self_signed:
            second_flag = sorted(self_signed)[0]

        elif self.incomplete:
            raise ValueError(
                "Self-signed certificate search incomplete"
            )

        else:
            second_flag = "no-self-signed"

        return [
            sorted(internal)[0],
            second_flag
        ]
