import ipaddress
import socket

import httpx
import pytest

from app import runner

PUBLIC = ipaddress.ip_address("93.184.215.14")


def resolver_of(*addresses):
    def resolve(host, port):
        return [ipaddress.ip_address(address) for address in addresses]

    return resolve


def recording(answer=None):
    """A transport that records the requests and answers each one."""
    seen = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if isinstance(answer, Exception):
            raise answer
        return answer or httpx.Response(200, text="pong")

    return httpx.MockTransport(handle), seen


def call(url="https://example.com/ping?x=1", *, method="GET", headers=None, body=None, resolver=None, transport=None):
    return runner.call(
        url,
        method,
        headers or {},
        body,
        resolver=resolver or resolver_of(str(PUBLIC)),
        transport=transport,
    )


def test_the_call_goes_to_the_checked_address():
    transport, seen = recording()
    outcome = call(transport=transport)
    assert outcome.ok and outcome.status_code == 200 and outcome.response == "pong" and outcome.error is None

    request = seen[0]
    assert str(request.url) == f"https://{PUBLIC}/ping?x=1"
    assert request.headers["host"] == "example.com"
    assert request.extensions["sni_hostname"] == "example.com"
    assert request.headers["user-agent"].startswith("RestPad-Cron/")


def test_the_port_body_and_headers_are_sent():
    transport, seen = recording()
    call(
        "http://example.com:8080/hook",
        method="POST",
        headers={"user-agent": "mine", "X-Token": "abc"},
        body='{"a": 1}',
        transport=transport,
    )
    request = seen[0]
    assert str(request.url) == f"http://{PUBLIC}:8080/hook"
    assert request.headers["host"] == "example.com:8080"
    assert request.headers.get_list("user-agent") == ["mine"]
    assert request.headers["x-token"] == "abc"
    assert request.content == b'{"a": 1}'
    assert "sni_hostname" not in request.extensions


def test_ipv6_addresses_are_bracketed():
    transport, seen = recording()
    call(resolver=resolver_of("2606:4700::6810:84e5"), transport=transport)
    assert str(seen[0].url) == "https://[2606:4700::6810:84e5]/ping?x=1"


def test_international_names_are_sent_in_ascii():
    transport, seen = recording()
    call("https://bücher.example/", transport=transport)
    assert seen[0].headers["host"] == "xn--bcher-kva.example"


@pytest.mark.parametrize(
    "addresses",
    [("10.0.0.5",), ("127.0.0.1",), ("169.254.169.254",), ("::1",), ("fd00::1",), (str(PUBLIC), "192.168.1.1")],
)
def test_a_host_that_leads_to_a_private_address_is_never_called(addresses):
    transport, seen = recording()
    outcome = call(resolver=resolver_of(*addresses), transport=transport)
    assert not outcome.ok and outcome.status_code is None
    assert outcome.error == "example.com leads to a private network address, which Cron Jobs can't call."
    assert seen == []


def test_a_private_address_in_the_url_is_refused_at_call_time_too():
    transport, seen = recording()
    outcome = call("http://10.0.0.1/", transport=transport)
    assert "private network address" in outcome.error and seen == []


def test_an_unknown_host():
    def missing(host, port):
        raise socket.gaierror("Name or service not known")

    outcome = call(resolver=missing)
    assert outcome.error == "The host name example.com couldn't be found."


def test_an_error_status_is_a_failed_run():
    transport, _ = recording(httpx.Response(503, text="down"))
    outcome = call(transport=transport)
    assert (outcome.ok, outcome.status_code, outcome.response) == (False, 503, "down")


def test_redirects_are_not_followed():
    transport, seen = recording(httpx.Response(302, headers={"Location": "http://10.0.0.1/"}))
    outcome = call(transport=transport)
    assert len(seen) == 1
    assert (outcome.ok, outcome.status_code) == (False, 302)
    assert outcome.error == "Redirected to http://10.0.0.1/. Cron Jobs don't follow redirects."


def test_a_timeout_says_so():
    transport, _ = recording(httpx.ReadTimeout("slow"))
    outcome = call(transport=transport)
    assert outcome.error == "No answer within 10 seconds." and outcome.status_code is None


def test_a_connection_failure_says_so():
    transport, _ = recording(httpx.ConnectError("refused"))
    assert call(transport=transport).error == "Couldn't connect to example.com."


def test_only_the_start_of_a_long_answer_is_kept():
    transport, _ = recording(httpx.Response(200, text="é" * 10_000))
    outcome = call(transport=transport)
    assert outcome.response == "é" * runner.RESPONSE_KEPT
