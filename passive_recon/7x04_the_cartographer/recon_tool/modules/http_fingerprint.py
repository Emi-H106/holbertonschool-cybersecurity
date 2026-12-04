#!/usr/bin/python3
"""HTTP fingerprinting with scope and redirect validation."""

import http.client
import re
import socket
import ssl

from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from core.logger import get_logger
from core.module_base import ModuleBase


class FingerprintParser(HTMLParser):
    """Extract generator metadata and asset paths."""

    def __init__(self):
        """Initialize HTML parser."""
        super().__init__()
        self.generators = []
        self.assets = []

    def handle_starttag(self, tag, attrs):
        """Inspect HTML tags."""
        attrs = dict(attrs)

        if tag == "meta":
            if attrs.get("name", "").lower() == "generator":
                content = attrs.get("content", "")
                if content:
                    self.generators.append(content)

        if tag in ("script", "link", "img"):
            path = attrs.get("src") or attrs.get("href")

            if path:
                self.assets.append(path)


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Connect to an approved IP while preserving TLS SNI."""

    def __init__(self, hostname, address, port, timeout):
        """Initialize a pinned HTTPS connection."""
        super().__init__(
            hostname,
            port=port,
            timeout=timeout,
            context=ssl.create_default_context()
        )
        self.address = address

    def connect(self):
        """Connect to the approved address."""
        raw = socket.create_connection(
            (self.address, self.port),
            self.timeout
        )

        try:
            self.sock = self._context.wrap_socket(
                raw,
                server_hostname=self.host
            )
        except Exception:
            raw.close()
            raise


class HTTPFingerprintModule(ModuleBase):
    """Fingerprint discovered HTTP and HTTPS services."""

    name = "http"
    dependencies = ("portscan",)

    timeout = 5
    max_redirects = 3
    max_body = 262144
    user_agent = "Vanguard-Cartographer/1.0"

    def __init__(self):
        """Initialize HTTP fingerprinting."""
        self.logger = get_logger("recon.http")
        self.findings = []

    def record_error(self, state, target, error):
        """Record HTTP errors without stopping the pipeline."""
        self.logger.warning("%s: %s", target, error)

        state.errors.append({
            "module": self.name,
            "target": target,
            "error": str(error)
        })

    def get_web_services(self, state):
        """Return HTTP services discovered by portscan."""
        services = {}

        for key, record in state.services.items():
            hostname, port, protocol = key

            if protocol != "tcp":
                continue

            if record.get("status") != "open":
                continue

            service = record.get("service", "").lower()
            tunnel = record.get("tunnel", "").lower()

            if "http" not in service:
                continue

            scheme = "http"

            if ("https" in service
                    or tunnel == "ssl"
                    or service.startswith("ssl/")):
                scheme = "https"

            services[(hostname, port)] = scheme

        return services

    def validate_url(self, state, url):
        """Validate URL scope and discovered endpoint."""
        try:
            parsed = urlsplit(url)
            hostname = parsed.hostname

            if parsed.scheme not in ("http", "https"):
                state.scope.record_block(
                    url, "unsupported HTTP scheme"
                )
                return None

            if parsed.username or parsed.password:
                state.scope.record_block(
                    url, "URL credentials"
                )
                return None

            if not hostname:
                return None

            if not state.scope.check(
                    hostname, "HTTP target"):
                return None

            port = parsed.port

            if port is None:
                port = 443 if parsed.scheme == "https" else 80

        except ValueError:
            state.scope.record_block(url, "invalid URL")
            return None

        services = self.get_web_services(state)

        if services.get((hostname, port)) != parsed.scheme:
            state.scope.record_block(
                url, "undiscovered HTTP endpoint"
            )
            return None

        record = state.services.get(
            (hostname, port, "tcp"), {}
        )

        address = record.get("ip")

        if not address:
            self.record_error(
                state, url, "No approved endpoint IP"
            )
            return None

        if not state.scope.check(address, "HTTP endpoint"):
            return None

        return parsed, hostname, port, address

    def request_once(self, state, url):
        """Issue one bounded HTTP request."""
        target = self.validate_url(state, url)

        if target is None:
            return None

        parsed, hostname, port, address = target

        path = parsed.path or "/"

        if parsed.query:
            path += "?" + parsed.query

        connection = None

        try:
            state.scope.rate_limit()

            if parsed.scheme == "https":
                connection = PinnedHTTPSConnection(
                    hostname, address, port, self.timeout
                )
            else:
                connection = http.client.HTTPConnection(
                    address,
                    port=port,
                    timeout=self.timeout
                )

            host_header = hostname

            if port != (
                    443 if parsed.scheme == "https" else 80):
                host_header = "{}:{}".format(hostname, port)

            connection.request(
                "GET",
                path,
                headers={
                    "Host": host_header,
                    "User-Agent": self.user_agent,
                    "Accept": "*/*",
                    "Accept-Encoding": "identity",
                    "Connection": "close"
                }
            )

            response = connection.getresponse()

            headers = {}

            for key, value in response.getheaders():
                key = key.lower()

                if key in headers:
                    headers[key] += "\n" + value
                else:
                    headers[key] = value

            body = response.read(
                self.max_body
            ).decode("utf-8", errors="replace")

            self.logger.info(
                "HTTP %s: %s", response.status, url
            )

            return {
                "url": url,
                "status": response.status,
                "headers": headers,
                "body": body
            }

        except (OSError, ValueError,
                http.client.HTTPException) as error:
            self.record_error(state, url, error)
            return None

        finally:
            if connection is not None:
                connection.close()

    def fetch(self, state, url):
        """Follow only validated in-scope redirects."""
        visited = set()

        for _ in range(self.max_redirects + 1):
            if url in visited:
                self.record_error(
                    state, url, "Redirect loop"
                )
                return None

            visited.add(url)

            response = self.request_once(state, url)

            if response is None:
                return None

            if response["status"] not in (
                    301, 302, 303, 307, 308):
                return response

            location = response["headers"].get("location")

            if not location:
                return response

            destination = urljoin(url, location)

            if self.validate_url(state, destination) is None:
                return response

            url = destination

        self.record_error(
            state, url, "Redirect limit exceeded"
        )

        return None

    def add_finding(self, state, hostname, technology,
                    version, category, evidence,
                    confidence="suspected"):
        """Store technology evidence through shared state."""
        finding = {
            "hostname": hostname,
            "technology": technology,
            "version": version,
            "category": category,
            "evidence": evidence,
            "confidence": confidence
        }

        if finding not in self.findings:
            self.findings.append(finding)

        state.add_technology(
            hostname,
            technology,
            source=self.name,
            version=version,
            category=category,
            evidence=[evidence],
            confidence=confidence
        )

    def parse_signature(self, value):
        """Extract a technology name and optional version."""
        match = re.match(
            r"([A-Za-z0-9_.+-]+)"
            r"(?:[/ ]([0-9][A-Za-z0-9_.+-]*))?",
            value.strip()
        )

        if not match:
            return "", ""

        return match.group(1), match.group(2) or ""

    def inspect_headers(self, state, hostname, headers):
        """Identify server, framework and language headers."""
        server = headers.get("server", "")

        if server:
            name, version = self.parse_signature(server)

            if name:
                self.add_finding(
                    state, hostname, name, version,
                    "server", "Server: " + server,
                    "declared"
                )

        powered = headers.get("x-powered-by", "")

        if powered:
            name, version = self.parse_signature(powered)

            if name:
                category = "framework"

                if name.lower() in (
                        "php", "python", "ruby", "java"):
                    category = "language"

                self.add_finding(
                    state, hostname, name, version,
                    category, "X-Powered-By: " + powered,
                    "declared"
                )

                if name.lower() == "django":
                    self.add_finding(
                        state, hostname, "Python", "",
                        "language", "Django framework"
                    )

        aspnet = headers.get("x-aspnet-version")

        if aspnet:
            self.add_finding(
                state, hostname, "ASP.NET", aspnet,
                "framework", "X-AspNet-Version",
                "declared"
            )

        cookies = headers.get("set-cookie", "").lower()

        signatures = {
            "csrftoken=": ("Django", "framework"),
            "laravel_session=": ("Laravel", "framework"),
            "jsessionid=": ("Java", "language"),
            "phpsessid=": ("PHP", "language")
        }

        for marker, signature in signatures.items():
            if marker in cookies:
                name, category = signature

                self.add_finding(
                    state, hostname, name, "",
                    category, "Cookie: " + marker
                )

    def inspect_body(self, state, hostname, url, body):
        """Inspect generator metadata and asset references."""
        parser = FingerprintParser()
        parser.feed(body)

        for generator in parser.generators:
            name, version = self.parse_signature(generator)

            if name:
                self.add_finding(
                    state, hostname, name, version,
                    "framework",
                    "Meta generator: " + generator,
                    "declared"
                )

        for asset in parser.assets:
            destination = urljoin(url, asset)

            try:
                asset_host = urlsplit(destination).hostname
            except ValueError:
                continue

            if asset_host:
                state.scope.check(
                    asset_host, "HTML asset reference"
                )

            signatures = {
                "/_next/static/": "Next.js",
                "/wp-content/": "WordPress",
                "jquery": "jQuery",
                "bootstrap": "Bootstrap"
            }

            for marker, technology in signatures.items():
                if marker in asset.lower():
                    self.add_finding(
                        state, hostname, technology, "",
                        "frontend", "Asset: " + asset
                    )

    def inspect_disclosures(self, state, hostname, base):
        """Collect public robots and security metadata."""
        paths = (
            "/robots.txt",
            "/.well-known/security.txt"
        )

        for path in paths:
            response = self.fetch(
                state, urljoin(base, path)
            )

            if response is None:
                continue

            if response["status"] != 200:
                continue

            state.add_host(
                hostname,
                source=self.name,
                disclosures=[{
                    "path": path,
                    "url": response["url"],
                    "content": response["body"]
                }]
            )

    def run(self, state):
        """Fingerprint HTTP services from shared state."""
        self.findings = []

        services = self.get_web_services(state)

        for endpoint, scheme in sorted(services.items()):
            hostname, port = endpoint

            base = "{}://{}:{}/".format(
                scheme, hostname, port
            )

            response = self.fetch(state, base)

            if response is None:
                continue

            actual_host = urlsplit(
                response["url"]
            ).hostname

            self.inspect_headers(
                state,
                actual_host,
                response["headers"]
            )

            self.inspect_body(
                state,
                actual_host,
                response["url"],
                response["body"]
            )

            self.inspect_disclosures(
                state, hostname, base
            )

    def get_flags(self):
        """Return portal server and framework signatures."""
        servers = []
        frameworks = []

        for finding in self.findings:
            hostname = finding["hostname"]

            if hostname.split(".")[0] != "portal":
                continue

            if finding["category"] == "server":
                if finding["version"]:
                    servers.append(finding)

            if finding["category"] == "framework":
                frameworks.append(finding)

        if not servers or not frameworks:
            raise ValueError(
                "Portal fingerprints are incomplete"
            )

        frameworks.sort(
            key=lambda item: (
                not bool(item["version"]),
                item["confidence"] != "declared"
            )
        )

        server = servers[0]
        framework = frameworks[0]

        server_flag = "{}/{}".format(
            server["technology"],
            server["version"]
        )

        framework_flag = framework["technology"]

        if framework["version"]:
            framework_flag += "/" + framework["version"]

        return [server_flag, framework_flag]
