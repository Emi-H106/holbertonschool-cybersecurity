#!/usr/bin/python3
"""Tests for HTTP fingerprinting."""

from unittest.mock import patch

from core.scope import ScopeGuard
from core.state import State
from modules.http_fingerprint import HTTPFingerprintModule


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
        80,
        source="portscan",
        status="open",
        service="http",
        ip=address
    )

    return state


def test_headers():
    """Identify server and framework headers."""
    state = make_state()
    module = HTTPFingerprintModule()

    headers = {
        "server": "nginx/1.18.0",
        "x-powered-by": "Django/3.2.18",
        "set-cookie": "sessionid=test; csrftoken=test"
    }

    module.inspect_headers(
        state, "portal.cartograph.example", headers
    )

    assert module.get_flags() == [
        "nginx/1.18.0",
        "Django/3.2.18"
    ]

    assert (
        "portal.cartograph.example", "python"
    ) in state.technologies


def test_html_metadata():
    """Extract generator and asset evidence."""
    state = make_state()
    module = HTTPFingerprintModule()

    body = """
    <html>
      <meta name="generator" content="Django/3.2.18">
      <script src="/assets/jquery.js"></script>
      <script src="https://external.example/app.js">
      </script>
    </html>
    """

    module.inspect_body(
        state,
        "portal.cartograph.example",
        "http://portal.cartograph.example/",
        body
    )

    assert (
        "portal.cartograph.example", "django"
    ) in state.technologies

    assert (
        "portal.cartograph.example", "jquery"
    ) in state.technologies

    assert state.blocked_out_of_scope


def test_web_services():
    """Select HTTP services from portscan findings."""
    state = make_state()
    module = HTTPFingerprintModule()

    services = module.get_web_services(state)

    assert services == {
        ("portal.cartograph.example", 80): "http"
    }


def test_scope_validation():
    """Reject external hosts and undiscovered ports."""
    state = make_state()
    module = HTTPFingerprintModule()

    assert module.validate_url(
        state, "http://portal.cartograph.example/"
    ) is not None

    assert module.validate_url(
        state, "http://external.example/"
    ) is None

    assert module.validate_url(
        state, "http://portal.cartograph.example:9999/"
    ) is None


def test_external_redirect():
    """Do not follow out-of-scope redirects."""
    state = make_state()
    module = HTTPFingerprintModule()

    response = {
        "url": "http://portal.cartograph.example/",
        "status": 302,
        "headers": {
            "location": "https://external.example/"
        },
        "body": ""
    }

    with patch.object(
        module, "request_once", return_value=response
    ) as mocked_request:

        module.fetch(
            state, "http://portal.cartograph.example/"
        )

        assert mocked_request.call_count == 1
        assert state.blocked_out_of_scope


def test_timeout():
    """Handle connection timeouts gracefully."""
    state = make_state()
    module = HTTPFingerprintModule()

    with patch(
        "modules.http_fingerprint."
        "http.client.HTTPConnection"
    ) as connection:

        connection.return_value.request.side_effect = (
            TimeoutError("Simulated timeout")
        )

        response = module.request_once(
            state, "http://portal.cartograph.example/"
        )

        assert response is None
        assert state.errors


def test_rate_limit():
    """Verify that consecutive requests are delayed."""
    state = make_state()

    with patch(
        "core.scope.time.monotonic",
        side_effect=[10.0, 10.0, 10.1, 10.5]
    ):
        with patch("core.scope.time.sleep") as sleep:
            state.scope.rate_limit()
            state.scope.rate_limit()

            sleep.assert_called_once()

            assert abs(
                sleep.call_args.args[0] - 0.4
            ) < 0.001
