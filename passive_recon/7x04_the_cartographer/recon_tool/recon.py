#!/usr/bin/python3
"""Entry point for the Cartographer reconnaissance tool."""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from core.logger import get_logger
from core.state import State
from core.scope import ScopeGuard
from core.orchestrator import Orchestrator
from core.correlation import CorrelationEngine
from output.attack_surface import AttackSurfaceGenerator


AUTHORIZED_DOMAIN = "cartograph.example"

OUTPUT_DIR = Path(__file__).resolve().parent

LOGGER = get_logger("recon")


# Offline release-date reference.
# These dates indicate release age, not vulnerability severity.
RELEASE_DATES = {
    ("nginx", "1.18.0"): date(2020, 4, 21),
    ("django", "3.2.18"): date(2023, 2, 14),
    ("openssh", "8.9p1"): date(2022, 2, 23),
    ("jquery", "3.4.1"): date(2019, 5, 1),
    ("jquery", "3.7.1"): date(2023, 8, 28),
    ("php", "7.4.3"): date(2020, 2, 20)
}


def parse_arguments():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description=(
            "Cartographer modular reconnaissance tool"
        )
    )

    parser.add_argument(
        "--domain",
        required=True,
        help="Authorized target domain"
    )

    parser.add_argument(
        "--module",
        choices=[
            "dns",
            "subdomain",
            "portscan",
            "http",
            "tls",
            "all"
        ],
        default="all",
        help="Run a selected module or the full pipeline"
    )

    parser.add_argument(
        "--output-dir",
        default=str(OUTPUT_DIR),
        help="Directory for generated attack surface maps"
    )

    return parser.parse_args()


def build_modules(selected):
    """Instantiate modules using lazy imports."""
    from modules.dns_module import DNSModule

    modules = [DNSModule()]

    if selected in (
            "subdomain", "portscan",
            "http", "tls", "all"):
        from modules.subdomain_module import SubdomainModule

        modules.append(SubdomainModule())

    if selected in (
            "portscan", "http", "tls", "all"):
        from modules.portscan_module import PortscanModule

        modules.append(PortscanModule())

    if selected in ("http", "all"):
        from modules.http_fingerprint import HTTPFingerprintModule

        modules.append(HTTPFingerprintModule())

    if selected in ("tls", "all"):
        from modules.tls_module import TLSModule

        modules.append(TLSModule())

    return modules


def get_priority_asset(assets):
    """Return the highest-priority in-scope asset."""
    candidates = [
        asset for asset in assets
        if asset.get("scope_status") == "in_scope"
    ]

    if not candidates:
        raise ValueError(
            "No in-scope assets available"
        )

    candidates.sort(
        key=lambda asset: (
            -asset.get("priority", 0),
            asset["id"]
        )
    )

    asset = candidates[0]
    hostname = asset["id"]

    services = [
        service
        for service in asset.get("services", [])
        if service.get("status") == "open"
    ]

    nonstandard_web = sorted({
        service["port"]
        for service in services
        if "http" in service.get(
            "service", ""
        ).lower()
        and service["port"] not in (80, 443)
    })

    if nonstandard_web:
        return "{}:{}".format(
            hostname,
            nonstandard_web[0]
        )

    ports = sorted(asset.get("ports", []))

    for preferred in (443, 80):
        if preferred in ports:
            return "{}:{}".format(
                hostname,
                preferred
            )

    if ports:
        return "{}:{}".format(
            hostname,
            ports[0]
        )

    return hostname


def collect_versions(assets):
    """Collect observed service and technology versions."""
    versions = {}

    for asset in assets:
        if asset.get("scope_status") != "in_scope":
            continue

        for service in asset.get("services", []):
            technology = (
                service.get("product")
                or service.get("service")
            )

            version = service.get("version")

            if not technology or not version:
                continue

            key = (
                str(technology).lower(),
                str(version)
            )

            versions[key] = (
                str(technology),
                str(version)
            )

        for finding in asset.get("technologies", []):
            technology = finding.get("technology")
            version = finding.get("version")

            if not technology or not version:
                continue

            key = (
                str(technology).lower(),
                str(version)
            )

            versions[key] = (
                str(technology),
                str(version)
            )

    return versions


def get_outdated_technology(assets):
    """Compare observed versions using known release dates."""
    versions = collect_versions(assets)

    candidates = []

    for key, finding in versions.items():
        released = RELEASE_DATES.get(key)

        if released is None:
            LOGGER.warning(
                "Release date unknown: %s/%s",
                finding[0],
                finding[1]
            )
            continue

        candidates.append((
            released,
            finding[0],
            finding[1]
        ))

    if not candidates:
        raise ValueError(
            "No comparable technology release dates"
        )

    candidates.sort(
        key=lambda item: (
            item[0],
            item[1].lower(),
            item[2]
        )
    )

    released, technology, version = candidates[0]

    LOGGER.info(
        "Oldest known release: %s/%s (%s)",
        technology,
        version,
        released.isoformat()
    )

    return "{}/{}".format(
        technology,
        version
    )


def count_in_scope_assets(assets):
    """Count correlated in-scope assets."""
    return sum(
        1 for asset in assets
        if asset.get("scope_status") == "in_scope"
    )


def get_full_run_flags(attack_map):
    """Extract the three flags from the final map."""
    assets = attack_map["assets"]

    return [
        get_priority_asset(assets),
        get_outdated_technology(assets),
        str(count_in_scope_assets(assets))
    ]


def run_full_pipeline(state, output_dir):
    """Correlate findings and generate both output files."""
    LOGGER.info(
        "Starting cross-module asset correlation"
    )

    correlation = CorrelationEngine()

    assets = correlation.correlate(state)

    generator = AttackSurfaceGenerator(
        output_dir=output_dir
    )

    json_path, markdown_path = generator.generate(
        state,
        assets
    )

    LOGGER.info(
        "JSON output: %s",
        json_path
    )

    LOGGER.info(
        "Markdown output: %s",
        markdown_path
    )

    attack_map = json.loads(
        json_path.read_text(encoding="utf-8")
    )

    if attack_map["run"].get("partial"):
        LOGGER.warning(
            "Attack surface map contains partial results"
        )

    if not attack_map["assets"]:
        LOGGER.warning(
            "No correlated assets were found. "
            "An empty attack surface map was generated."
        )
        return []

    return get_full_run_flags(attack_map)


def check_domain_resolution(domain, scope):
    """Check whether the authorized domain resolves."""
    import dns.exception
    import dns.resolver

    scope.require_dns_name(domain)

    resolver = dns.resolver.Resolver(configure=False)

    resolver.nameservers = ["127.0.0.1"]
    resolver.timeout = 2
    resolver.lifetime = 4

    for record_type in ("A", "AAAA"):
        try:
            answers = resolver.resolve(
                domain,
                record_type,
                search=False
            )

            if answers:
                LOGGER.info(
                    "Domain resolution successful: %s",
                    domain
                )

                return True

        except dns.resolver.NXDOMAIN:
            LOGGER.error(
                "Domain does not resolve: %s",
                domain
            )

            return False

        except dns.resolver.NoAnswer:
            continue

        except dns.exception.Timeout as error:
            LOGGER.warning(
                "DNS resolution timeout for %s: %s",
                domain,
                error
            )

        except dns.exception.DNSException as error:
            LOGGER.warning(
                "DNS resolution failed for %s: %s",
                domain,
                error
            )

        except OSError as error:
            LOGGER.warning(
                "DNS network failure for %s: %s",
                domain,
                error
            )

    LOGGER.error(
        "Unable to resolve domain: %s",
        domain
    )

    return False


def main():
    """Run the selected reconnaissance pipeline."""
    args = parse_arguments()

    domain = args.domain.strip().lower().rstrip(".")

    # Reject unauthorized domains before loading dependencies.
    if domain != AUTHORIZED_DOMAIN:
        LOGGER.error(
            "Unauthorized target domain: %s",
            domain
        )

        return 1

    try:
        state = State(domain)

        scope = ScopeGuard(
            domain,
            state=state
        )

        # Reject non-resolving domains before active scans.
        if not check_domain_resolution(domain, scope):
            return 1

        modules = build_modules(args.module)

        orchestrator = Orchestrator(
            modules,
            scope=scope
        )

        LOGGER.info(
            "Starting reconnaissance for %s",
            domain
        )

        LOGGER.info(
            "Selected execution mode: %s",
            args.module
        )

        orchestrator.run(state)

        if args.module == "all":
            flags = run_full_pipeline(
                state,
                args.output_dir
            )

            if state.failed_modules:
                LOGGER.error(
                    "Full pipeline incomplete: %s",
                    state.failed_modules
                )

                return 1

            if not flags:
                LOGGER.error(
                    "No findings available for flag generation"
                )

                return 1

        else:
            if args.module in state.failed_modules:
                LOGGER.error(
                    "Selected module failed: %s",
                    args.module
                )

                return 1

            selected = next(
                module for module in modules
                if module.name == args.module
            )

            flags = selected.get_flags()

        for flag in flags:
            print(flag)

        return 0

    except KeyboardInterrupt:
        LOGGER.error(
            "Reconnaissance interrupted by user"
        )

        return 130

    except ImportError as error:
        LOGGER.error(
            "Missing or incompatible dependency: %s. "
            "Install the packages in requirements.txt.",
            error
        )

        return 1

    except TimeoutError as error:
        LOGGER.error(
            "Reconnaissance timeout: %s",
            error
        )

        return 1

    except OSError as error:
        LOGGER.error(
            "Network or filesystem failure: %s",
            error
        )

        return 1

    except Exception as error:
        LOGGER.error(
            "Reconnaissance failed: %s",
            error
        )

        return 1


if __name__ == "__main__":
    sys.exit(main())
