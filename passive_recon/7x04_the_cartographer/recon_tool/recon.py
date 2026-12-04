#!/usr/bin/python3
"""Command-line entry point for the reconnaissance tool."""

import argparse
import sys

from core.logger import get_logger
from core.orchestrator import Orchestrator
from core.scope import ScopeGuard
from core.state import State

from modules.dns_module import DNSModule
from modules.subdomain_module import SubdomainModule
from modules.portscan_module import PortscanModule
from modules.http_fingerprint import HTTPFingerprintModule
from modules.tls_module import TLSModule


AUTHORIZED_DOMAIN = "cartograph.example"


def main():
    """Run the requested reconnaissance module."""
    parser = argparse.ArgumentParser(
        description="Modular reconnaissance tool"
    )

    parser.add_argument(
        "--domain",
        required=True,
        help="Authorized target domain"
    )

    parser.add_argument(
        "--module",
        choices=[
            "dns", "subdomain", "portscan",
            "http", "tls"
        ],
        default="dns",
        help="Reconnaissance module to execute"
    )

    args = parser.parse_args()
    logger = get_logger("recon")

    domain = ScopeGuard.normalize(args.domain)

    if domain != AUTHORIZED_DOMAIN:
        logger.error(
            "Unauthorized domain: %s", domain
        )
        return 1

    state = State(domain)
    scope = ScopeGuard(AUTHORIZED_DOMAIN, state)

    dns_module = DNSModule()

    modules = [dns_module]
    selected = dns_module

    if args.module in (
            "subdomain", "portscan", "http", "tls"):
        selected = SubdomainModule()
        modules.append(selected)

    if args.module in ("portscan", "http", "tls"):
        selected = PortscanModule()
        modules.append(selected)

    if args.module == "http":
        selected = HTTPFingerprintModule()
        modules.append(selected)

    if args.module == "tls":
        selected = TLSModule()
        modules.append(selected)

    try:
        orchestrator = Orchestrator(modules, scope)
        orchestrator.run(state)

        if selected.name in state.failed_modules:
            logger.error(
                "Module failed: %s", selected.name
            )
            return 1

        for flag in selected.get_flags():
            print(flag)

    except Exception as error:
        logger.error(
            "Reconnaissance failed: %s", error
        )
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
