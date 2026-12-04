#!/usr/bin/python3
"""Command-line entry point for the reconnaissance tool."""

import argparse
import sys

from core.logger import get_logger
from core.orchestrator import Orchestrator
from core.scope import ScopeGuard
from core.state import State
from modules.dns_module import DNSModule


AUTHORIZED_DOMAIN = "cartograph.example"


def main():
    """Parse arguments and execute the reconnaissance pipeline."""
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
        choices=["dns"],
        default="dns",
        help="Reconnaissance module to execute"
    )

    args = parser.parse_args()
    logger = get_logger("recon")

    domain = ScopeGuard.normalize(args.domain)

    if domain != AUTHORIZED_DOMAIN:
        logger.error("Unauthorized domain: %s", domain)
        return 1

    state = State(domain)
    scope = ScopeGuard(AUTHORIZED_DOMAIN, state)
    module = DNSModule()

    try:
        orchestrator = Orchestrator([module], scope)
        orchestrator.run(state)

        if module.name in state.failed_modules:
            logger.error("DNS module failed")
            return 1

        flags = module.get_flags()

        for flag in flags:
            print(flag)

    except Exception as error:
        logger.error("Reconnaissance failed: %s", error)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
