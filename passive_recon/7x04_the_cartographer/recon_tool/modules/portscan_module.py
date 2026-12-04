#!/usr/bin/python3
"""Scope-aware Nmap wrapper with structured XML parsing."""

import ipaddress
import subprocess
import xml.etree.ElementTree as ET

from core.logger import get_logger
from core.module_base import ModuleBase


class PortscanModule(ModuleBase):
    """Scan authorized assets and store service findings."""

    name = "portscan"
    dependencies = ("dns", "subdomain")

    confidence_threshold = 8
    scan_timeout = 900
    standard_ports = {
        21, 22, 23, 25, 53, 80, 110, 143,
        443, 465, 587, 993, 995
    }

    def __init__(self):
        """Initialize the port scan module."""
        self.logger = get_logger("recon.portscan")
        self.findings = []

    def record_error(self, state, target, error):
        """Record a scan or parsing failure."""
        self.logger.warning(
            "%s: %s", target, error
        )

        state.errors.append({
            "module": self.name,
            "target": target,
            "error": str(error)
        })

    def collect_targets(self, state):
        """Collect resolved and authorized assets by IP."""
        targets = {}

        domain_record = state.domains.get(
            state.authorized_domain, {}
        )

        wildcard_ips = set(
            domain_record.get("wildcard_ips", [])
        )

        for hostname, host in sorted(state.hosts.items()):
            if not state.scope.check(
                    hostname, "portscan hostname"):
                continue

            if not state.scope.is_domain_in_scope(hostname):
                continue

            for address in host.get("ips", []):
                try:
                    ip = ipaddress.ip_address(address)
                except ValueError:
                    self.record_error(
                        state, hostname, "Invalid IP address"
                    )
                    continue

                address = str(ip)

                if address in wildcard_ips:
                    self.logger.info(
                        "Skipping wildcard IP: %s", address
                    )
                    continue

                # Restrict scans to the isolated lab network.
                lab_network = ipaddress.ip_network(
                    "127.40.0.0/24"
                )

                if ip not in lab_network:
                    state.scope.record_block(
                        address, "portscan lab network"
                    )
                    continue

                if not state.scope.register_resolved_ip(
                        hostname, address):
                    continue

                if not state.scope.check(
                        address, "portscan target"):
                    continue

                targets.setdefault(address, set())
                targets[address].add(hostname)

        return targets

    def build_command(self, address):
        """Build a bounded TCP connect scan command."""
        return [
            "/usr/bin/nmap",
            "-sT",
            "-sV",
            "-T3",
            "-p-",
            "-Pn",
            "-n",
            "--max-rate", "200",
            "--max-retries", "2",
            "--host-timeout", "840s",
            "-oX", "-",
            address
        ]

    def run_nmap(self, state, address):
        """Execute Nmap and preserve partial scan results."""
        state.scope.require(address, "nmap execution")

        command = self.build_command(address)

        self.logger.info(
            "Starting Nmap scan: %s", address
        )

        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=self.scan_timeout,
                check=False
            )

            if result.returncode != 0:
                self.record_error(
                    state,
                    address,
                    "Nmap exited with status {}".format(
                        result.returncode
                    )
                )

                self.logger.warning(
                    "Scan failed for %s; preserving partial results",
                    address
                )

            return result.stdout or ""

        except subprocess.TimeoutExpired as error:
            self.record_error(
                state,
                address,
                "Nmap timeout: {}".format(error)
            )

            partial_output = error.stdout or ""

            if isinstance(partial_output, bytes):
                partial_output = partial_output.decode(
                    "utf-8",
                    errors="replace"
                )

            self.logger.warning(
                "Timeout for %s; preserving partial results",
                address
            )

            return partial_output

        except OSError as error:
            self.record_error(
                state,
                address,
                "Network or subprocess failure: {}".format(
                    error
                )
            )

            self.logger.warning(
                "Preserving previously collected partial results"
            )

            return ""

    def parse_port(self, element):
        """Extract an open port and service information."""
        port_state = element.find("state")

        if port_state is None:
            return None

        if port_state.get("state") != "open":
            return None

        try:
            port = int(element.get("portid", "0"))
        except ValueError:
            return None

        if not 1 <= port <= 65535:
            return None

        protocol = element.get("protocol", "")

        if protocol != "tcp":
            return None

        service = element.find("service")

        finding = {
            "port": port,
            "protocol": protocol,
            "status": "open",
            "service": "unknown",
            "product": "",
            "version": "",
            "banner": "",
            "method": "",
            "nmap_confidence": 0,
            "confidence": "unknown"
        }

        if service is None:
            return finding

        try:
            confidence = int(service.get("conf", "0"))
        except ValueError:
            confidence = 0

        confidence = max(0, min(10, confidence))

        product = service.get("product", "")
        version = service.get("version", "")
        extra = service.get("extrainfo", "")
        method = service.get("method", "")

        banner = " ".join(
            value for value in (product, version, extra)
            if value
        )

        finding.update({
            "service": service.get("name", "unknown"),
            "product": product,
            "version": version,
            "banner": banner,
            "method": method,
            "tunnel": service.get("tunnel", ""),
            "nmap_confidence": confidence
        })

        if version:
            if (confidence >= self.confidence_threshold
                    and method == "probed"):
                finding["confidence"] = "confirmed"
            else:
                finding["confidence"] = "suspected"

        return finding

    def parse_xml(self, state, address, output):
        """Parse complete port elements from Nmap XML."""
        if not output.strip():
            self.record_error(
                state, address, "Empty Nmap XML output"
            )
            return []

        parser = ET.XMLPullParser(
            events=("start", "end")
        )

        findings = []
        current_addresses = set()

        try:
            parser.feed(output)

            for event, element in parser.read_events():
                if event == "start" and element.tag == "host":
                    current_addresses = set()

                elif (event == "end"
                      and element.tag == "address"):
                    current_addresses.add(
                        element.get("addr", "")
                    )

                elif (event == "end"
                      and element.tag == "port"):
                    if address not in current_addresses:
                        continue

                    finding = self.parse_port(element)

                    if finding is not None:
                        findings.append(finding)

            parser.close()

        except ET.ParseError as error:
            self.record_error(
                state,
                address,
                "Malformed or truncated XML: {}".format(
                    error
                )
            )

        return findings

    def save_findings(self, state, hostname, address,
                      findings):
        """Store findings through the shared state."""
        for finding in findings:
            data = dict(finding)

            port = data.pop("port")
            protocol = data.pop("protocol")

            data["ip"] = address
            data["evidence"] = "nmap XML"
            data["evidence_scope"] = "ip_endpoint"

            state.add_service(
                hostname,
                port,
                protocol=protocol,
                source=self.name,
                **data
            )

            record = dict(finding)
            record["hostname"] = hostname
            record["ip"] = address

            self.findings.append(record)

            self.logger.info(
                "Open port: %s:%s %s %s %s",
                hostname,
                port,
                finding["service"],
                finding["product"],
                finding["version"]
            )

    def run(self, state):
        """Scan unique authorized IPs and store results."""
        self.findings = []

        targets = self.collect_targets(state)

        self.logger.info(
            "Scanning %d unique IP addresses",
            len(targets)
        )

        for address, hostnames in sorted(targets.items()):
            output = self.run_nmap(state, address)

            findings = self.parse_xml(
                state, address, output
            )

            for hostname in sorted(hostnames):
                self.save_findings(
                    state,
                    hostname,
                    address,
                    findings
                )

        self.logger.info(
            "Port scan completed: %d service records",
            len(self.findings)
        )

    def get_flags(self):
        """Return management and portal service flags."""
        management = []
        portal = []

        for finding in self.findings:
            hostname = finding["hostname"]
            port = finding["port"]
            label = hostname.split(".")[0]

            if (
                any(pattern in label for pattern in (
                    "admin", "management", "mgmt",
                    "internal", "backend"
                ))
                and port not in self.standard_ports
                and finding["service"] in (
                    "http", "https", "http-alt",
                    "https-alt", "ssl/http"
                )
            ):
                management.append(finding)

            if (
                label == "portal"
                and finding["product"]
                and finding["version"]
            ):
                portal.append(finding)

        if not management:
            raise ValueError(
                "No management interface candidate found"
            )

        if not portal:
            raise ValueError(
                "No portal service version found"
            )

        management.sort(
            key=lambda item: (
                item["hostname"],
                item["port"]
            )
        )

        portal.sort(
            key=lambda item: (
                item["confidence"] != "confirmed",
                item["port"] not in (80, 443),
                -item["nmap_confidence"],
                item["port"]
            )
        )

        management_flag = "{}:{}".format(
            management[0]["hostname"],
            management[0]["port"]
        )

        portal_flag = "{}/{}".format(
            portal[0]["product"],
            portal[0]["version"]
        )

        return [management_flag, portal_flag]
