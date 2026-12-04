#!/usr/bin/python3
"""Generate structured and human-readable attack surface maps."""

import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from core.correlation import CorrelationEngine
from core.logger import get_logger


class AttackSurfaceGenerator:
    """Generate attack surface reports from correlated state."""

    standard_web_ports = {80, 443}

    def __init__(self, output_dir="."):
        """Initialize the output generator."""
        self.output_dir = Path(output_dir)
        self.logger = get_logger("recon.attack_surface")

    @staticmethod
    def is_expired(value, now):
        """Check whether a certificate expiry date has passed."""
        if not value:
            return False

        try:
            expiry = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )

            if expiry.tzinfo is None:
                expiry = expiry.replace(
                    tzinfo=timezone.utc
                )

            return expiry < now

        except (ValueError, TypeError, AttributeError):
            return False

    def calculate_priority(self, asset, now):
        """Calculate priority scores and target justification."""
        score = 0
        reasons = []

        labels = [
            hostname.split(".")[0]
            for hostname in asset.get("hostnames", [])
        ]

        keywords = (
            "admin", "internal", "management",
            "mgmt", "backend"
        )

        if any(
            keyword in label
            for label in labels
            for keyword in keywords
        ):
            score += 30

            reasons.append(
                "Hostname suggests an internal or "
                "administrative service."
            )

        ports = asset.get("ports", [])
        services = asset.get("services", [])

        nonstandard = sorted({
            service["port"]
            for service in services
            if service.get("status") == "open"
            and "http" in service.get(
                "service", ""
            ).lower()
            and service["port"]
            not in self.standard_web_ports
        })

        if nonstandard:
            score += 25

            reasons.append(
                "Web service detected on non-standard "
                "port(s): {}.".format(
                    ", ".join(map(str, nonstandard))
                )
            )

        tls = asset.get("tls") or {}
        certificates = tls.get("certificates", [])

        if any(
            cert.get("self_signed")
            for cert in certificates
        ):
            score += 20

            reasons.append(
                "A certificate has matching subject and "
                "issuer; trust configuration needs review."
            )

        if any(
            self.is_expired(
                cert.get("expiry")
                or cert.get("not_after"),
                now
            )
            for cert in certificates
        ):
            score += 20

            reasons.append(
                "An expired TLS certificate was observed."
            )

        frameworks = sorted({
            tech.get("technology", "unknown")
            for tech in asset.get("technologies", [])
            if tech.get("category") == "framework"
        })

        if frameworks:
            score += 10

            reasons.append(
                "Framework fingerprint(s): {}. "
                "Version claims require validation.".format(
                    ", ".join(frameworks)
                )
            )

        versioned = [
            service for service in services
            if service.get("version")
            and service.get("status") == "open"
        ]

        if versioned:
            score += min(len(versioned) * 5, 20)

            reasons.append(
                "{} open service record(s) contain "
                "version information.".format(
                    len(versioned)
                )
            )

        if ports:
            score += min(len(ports) * 2, 20)

            reasons.append(
                "{} distinct open port number(s) "
                "increase the review surface.".format(
                    len(ports)
                )
            )

        if not reasons:
            reasons.append(
                "Limited evidence is available. "
                "Additional authorized validation is needed."
            )

        return score, reasons

    @staticmethod
    def normalize_confidence(asset):
        """Preserve or explicitly mark finding confidence."""
        asset.setdefault("confidence", "unknown")

        collections = [
            asset.get("services", []),
            asset.get("technologies", []),
            asset.get("dns_records", []),
            asset.get("disclosures", [])
        ]

        tls = asset.get("tls") or {}

        collections.append(
            tls.get("certificates", [])
        )

        for collection in collections:
            for finding in collection:
                if isinstance(finding, dict):
                    finding.setdefault(
                        "confidence", "unknown"
                    )

    def build_map(self, state, assets=None):
        """Build a structured map from correlated findings."""
        if assets is None:
            assets = CorrelationEngine().correlate(state)

        assets = deepcopy(assets)
        now = datetime.now(timezone.utc)

        for asset in assets:
            self.normalize_confidence(asset)

            # Preserve resolved network information.
            asset["network"] = {
                "hostnames": list(
                    asset.get("hostnames", [])
                ),
                "resolved_ips": list(
                    asset.get("ips", [])
                ),
                "open_ports": list(
                    asset.get("ports", [])
                )
            }

            # Preserve service and technology versions.
            asset["versions"] = {
                "services": [
                    {
                        "port": service.get("port"),
                        "protocol": service.get("protocol"),
                        "service": service.get("service"),
                        "product": service.get("product"),
                        "version": service.get("version"),
                        "confidence": service.get(
                            "confidence", "unknown"
                        )
                    }
                    for service in asset.get("services", [])
                    if service.get("version")
                ],
                "technologies": [
                    {
                        "technology": tech.get("technology"),
                        "version": tech.get("version"),
                        "confidence": tech.get(
                            "confidence", "unknown"
                        )
                    }
                    for tech in asset.get("technologies", [])
                    if tech.get("version")
                ]
            }

            score, reasons = self.calculate_priority(
                asset, now
            )

            asset["priority"] = score
            asset["priority_reasons"] = reasons

        assets.sort(
            key=lambda asset: (
                -asset["priority"],
                asset["id"]
            )
        )

        return {
            "run": {
                "authorized_domain":
                    state.authorized_domain,
                "generated_at": now.isoformat(),
                "modules_executed":
                    list(state.modules_executed),
                "failed_modules":
                    deepcopy(state.failed_modules),
                "blocked_out_of_scope":
                    deepcopy(state.blocked_out_of_scope),
                "errors": deepcopy(state.errors),
                "execution_history":
                    deepcopy(state.execution_history),
                "total_assets": len(assets),
                "partial": bool(
                    state.failed_modules
                    or state.errors
                    or any(
                        asset.get("partial", False)
                        for asset in assets
                    )
                )
            },
            "assets": assets
        }

    @staticmethod
    def clean_text(value):
        """Escape text for safe Markdown presentation."""
        value = " ".join(str(value).split())

        for character in (
                "\\", "`", "*", "_", "{", "}",
                "[", "]", "<", ">", "|", "#"):
            value = value.replace(
                character, "\\" + character
            )

        return value

    def build_markdown(self, attack_map):
        """Generate the human-readable attack surface map."""
        run = attack_map["run"]
        assets = attack_map["assets"]
        clean = self.clean_text

        lines = [
            "# Attack Surface Map",
            "",
            "## Top Five Priority Targets",
            ""
        ]

        targets = [
            asset for asset in assets
            if asset.get("scope_status") == "in_scope"
        ][:5]

        if not targets:
            lines.extend([
                "No in-scope assets were identified.",
                ""
            ])

        for rank, asset in enumerate(targets, start=1):
            lines.extend([
                "### {}. {}".format(
                    rank, clean(asset["id"])
                ),
                "",
                "**Priority score:** {}".format(
                    asset["priority"]
                ),
                "",
                "{} Confidence: {}. {}".format(
                    clean(" ".join(
                        asset["priority_reasons"]
                    )),
                    clean(asset["confidence"]),
                    "Results are partial."
                    if asset.get("partial")
                    else "Further validation is required."
                ),
                ""
            ])

        lines.extend([
            "## Run Metadata",
            "",
            "- Authorized domain: {}".format(
                clean(run["authorized_domain"])
            ),
            "- Generated at: {}".format(
                clean(run["generated_at"])
            ),
            "- Total correlated assets: {}".format(
                run["total_assets"]
            ),
            "- Partial results: {}".format(
                "Yes" if run["partial"] else "No"
            ),
            "- Modules executed: {}".format(
                clean(", ".join(
                    run["modules_executed"]
                ) or "None")
            ),
            "- Failed modules: {}".format(
                clean(", ".join(
                    map(str, run["failed_modules"])
                ) or "None")
            ),
            "",
            "## Asset Inventory",
            "",
            "| Asset | IP addresses | Open ports | Priority |",
            "| --- | --- | --- | --- |"
        ])

        for asset in assets:
            lines.append(
                "| {} | {} | {} | {} |".format(
                    clean(asset["id"]),
                    clean(", ".join(
                        asset.get("ips", [])
                    ) or "Unknown"),
                    clean(", ".join(
                        map(str, asset.get("ports", []))
                    ) or "None observed"),
                    asset["priority"]
                )
            )

        lines.extend([
            "",
            "## Detailed Findings",
            ""
        ])

        for asset in assets:
            lines.extend([
                "### {}".format(clean(asset["id"])),
                "",
                "- Confidence: {}".format(
                    clean(asset["confidence"])
                ),
                "- Evidence sources: {}".format(
                    clean(", ".join(
                        asset.get("evidence_sources", [])
                    ) or "Unknown")
                ),
                "- Scope status: {}".format(
                    clean(asset["scope_status"])
                ),
                "",
                "**Services**",
                ""
            ])

            services = asset.get("services", [])

            if not services:
                lines.append(
                    "No service findings available."
                )

            for service in services:
                lines.append(
                    "- {}/{}: {} {} {} "
                    "(confidence: {})".format(
                        service.get("port", "?"),
                        clean(service.get(
                            "protocol", "unknown"
                        )),
                        clean(service.get(
                            "service", "unknown"
                        )),
                        clean(service.get("product", "")),
                        clean(service.get("version", "")),
                        clean(service.get(
                            "confidence", "unknown"
                        ))
                    )
                )

            lines.extend([
                "",
                "**Technologies**",
                ""
            ])

            technologies = asset.get(
                "technologies", []
            )

            if not technologies:
                lines.append(
                    "No technology findings available."
                )

            for tech in technologies:
                lines.append(
                    "- {} {} (confidence: {})".format(
                        clean(tech.get(
                            "technology", "unknown"
                        )),
                        clean(tech.get("version") or ""),
                        clean(tech.get(
                            "confidence", "unknown"
                        ))
                    )
                )

            lines.extend([
                "",
                "**TLS certificates**",
                ""
            ])

            tls = asset.get("tls") or {}
            certificates = tls.get(
                "certificates", []
            )

            if not certificates:
                lines.append(
                    "No TLS certificate findings available."
                )

            for cert in certificates:
                lines.extend([
                    "- Port: {}".format(
                        cert.get("port", "?")
                    ),
                    "  - Subject: {}".format(
                        clean(cert.get(
                            "subject", "unknown"
                        ))
                    ),
                    "  - Issuer: {}".format(
                        clean(cert.get(
                            "issuer", "unknown"
                        ))
                    ),
                    "  - Expiry: {}".format(
                        clean(
                            cert.get("expiry")
                            or cert.get("not_after")
                            or "unknown"
                        )
                    ),
                    "  - Self-signed indicator: {}".format(
                        clean(cert.get(
                            "self_signed", "unknown"
                        ))
                    ),
                    "  - Confidence: {}".format(
                        clean(cert.get(
                            "confidence", "unknown"
                        ))
                    )
                ])

            if tls.get("san"):
                lines.append(
                    "- SANs: {}".format(
                        clean(", ".join(tls["san"]))
                    )
                )

            lines.append("")

        lines.extend([
            "## Blocked Out-of-Scope References",
            ""
        ])

        blocked = run["blocked_out_of_scope"]

        if not blocked:
            lines.append(
                "No blocked references were recorded."
            )

        for entry in blocked:
            if isinstance(entry, dict):
                lines.append(
                    "- {}: {} ({})".format(
                        clean(entry.get("target", "unknown")),
                        clean(entry.get("action", "unknown")),
                        clean(entry.get("reason", "unknown"))
                    )
                )
            else:
                lines.append("- {}".format(clean(entry)))

        lines.extend([
            "",
            "## Errors and Partial Results",
            ""
        ])

        if not run["errors"]:
            lines.append("No errors were recorded.")

        for error in run["errors"]:
            if isinstance(error, dict):
                lines.append(
                    "- {}: {} - {}".format(
                        clean(error.get("module", "unknown")),
                        clean(error.get("target", "unknown")),
                        clean(error.get("error", "unknown"))
                    )
                )
            else:
                lines.append("- {}".format(clean(error)))

        lines.extend([
            "",
            "## Limitations and Uncertainty",
            "",
            "- Priority scores are reconnaissance heuristics, "
            "not CVSS scores or confirmed vulnerabilities.",
            "- Service banners and HTTP version declarations "
            "may be inaccurate or deliberately misleading.",
            "- Shared IP addresses do not prove that virtual "
            "hosts represent the same application.",
            "- Certificate SANs do not prove that every "
            "listed hostname is an active asset.",
            "- A matching certificate subject and issuer "
            "does not independently verify its signature.",
            "- Missing findings do not establish the absence "
            "of services or vulnerabilities.",
            "- Findings with unknown confidence require "
            "additional validation.",
            "- Partial results and module failures must be "
            "considered during subsequent analysis.",
            ""
        ])

        return "\n".join(lines)

    def generate(self, state, assets=None):
        """Write JSON and Markdown from the same asset map."""
        attack_map = self.build_map(state, assets)

        self.output_dir.mkdir(
            parents=True, exist_ok=True
        )

        json_path = (
            self.output_dir / "attack_surface.json"
        )

        markdown_path = (
            self.output_dir / "attack_surface.md"
        )

        json_content = json.dumps(
            attack_map,
            indent=2,
            ensure_ascii=False
        ) + "\n"

        markdown_content = self.build_markdown(
            attack_map
        )

        json_path.write_text(
            json_content, encoding="utf-8"
        )

        markdown_path.write_text(
            markdown_content, encoding="utf-8"
        )

        self.logger.info(
            "Generated attack surface map: %d assets",
            len(attack_map["assets"])
        )

        return json_path, markdown_path
