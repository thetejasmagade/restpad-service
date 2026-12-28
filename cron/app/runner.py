"""Sends one Cron Job's request, safely.

A job's URL is chosen by its owner, so the service must never be made to call
its own network: localhost, private ranges or cloud metadata addresses. The
host is resolved here, every address it resolves to is checked, and the
connection goes to the checked address, so DNS can't answer differently a
moment later. Redirects aren't followed, because the new address would need
the same checks.
"""

import ipaddress
import socket
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

import httpx

from .requests import blocked_address

TIMEOUT_SECONDS = 10
DNS_TIMEOUT_SECONDS = 5
RESPONSE_KEPT = 2048  # characters of the answer's body kept in the run history
USER_AGENT = "RestPad-Cron/1.0 (+https://restpad.netlify.app)"

Address = ipaddress.IPv4Address | ipaddress.IPv6Address
Resolver = Callable[[str, int], list[Address]]

_dns = ThreadPoolExecutor(max_workers=4, thread_name_prefix="cron-dns")


@dataclass(frozen=True)
class Outcome:
    status_code: int | None
    ok: bool
    duration_ms: int
    error: str | None
    response: str | None


class Refused(Exception):
    """The call can't be made; the message says why, for the run history."""


def system_resolver(host: str, port: int) -> list[Address]:
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [ipaddress.ip_address(info[4][0].split("%")[0]) for info in infos]


def _resolve(host: str, port: int, resolver: Resolver) -> Address:
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        addresses = [literal]
    else:
        try:
            addresses = _dns.submit(resolver, host, port).result(timeout=DNS_TIMEOUT_SECONDS)
        except FutureTimeout:
            raise Refused(f"Looking up {host} took longer than {DNS_TIMEOUT_SECONDS} seconds.") from None
        except (OSError, UnicodeError):
            raise Refused(f"The host name {host} couldn't be found.") from None
    if not addresses:
        raise Refused(f"The host name {host} couldn't be found.")
    # Every address, not only the first: a host can mix public and private ones.
    if any(blocked_address(address) for address in addresses):
        raise Refused(f"{host} leads to a private network address, which Cron Jobs can't call.")
    return addresses[0]


def _ascii(host: str) -> str:
    """The host as DNS and the Host header spell it: international names in
    their xn-- form."""
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError:
        raise Refused(f"The host name {host} isn't valid.") from None


def _pinned(url: str, address: Address) -> tuple[str, str]:
    """The URL with its host swapped for the checked address, and the Host
    header the server expects."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    host_header = f"[{host}]" if ":" in host else _ascii(host)
    literal = f"[{address}]" if address.version == 6 else str(address)
    netloc = literal
    if parts.port is not None:
        host_header += f":{parts.port}"
        netloc += f":{parts.port}"
    return urlunsplit((parts.scheme, netloc, parts.path or "/", parts.query, "")), host_header


def call(
    url: str,
    method: str,
    headers: dict[str, str],
    body: str | None,
    *,
    resolver: Resolver = system_resolver,
    transport: httpx.BaseTransport | None = None,
) -> Outcome:
    started = time.monotonic()

    def outcome(status_code=None, ok=False, error=None, response=None) -> Outcome:
        return Outcome(status_code, ok, int((time.monotonic() - started) * 1000), error, response)

    parts = urlsplit(url)
    host = parts.hostname or ""
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        lookup = host if ":" in host else _ascii(host)
        address = _resolve(lookup, port, resolver)
        target, host_header = _pinned(url, address)
    except Refused as refused:
        return outcome(error=str(refused))

    # The owner's headers win over the default User-Agent, whatever their case.
    sent_headers = httpx.Headers({"User-Agent": USER_AGENT})
    sent_headers.update(headers)
    sent_headers["Host"] = host_header
    extensions = {"sni_hostname": lookup} if parts.scheme == "https" else {}

    try:
        # trust_env=False: no proxy from the environment, which could reach private hosts.
        client = httpx.Client(transport=transport, timeout=TIMEOUT_SECONDS, follow_redirects=False, trust_env=False)
        with client:
            request = client.build_request(
                method,
                target,
                headers=sent_headers,
                content=body.encode() if body is not None else None,
                extensions=extensions,
            )
            answer = client.send(request, stream=True)
            try:
                kept = _read_start(answer)
                status = answer.status_code
            finally:
                answer.close()
    except httpx.TimeoutException:
        return outcome(error=f"No answer within {TIMEOUT_SECONDS} seconds.")
    except httpx.ConnectError as error:
        reason = str(error)
        if "CERTIFICATE_VERIFY_FAILED" in reason or "certificate" in reason.lower():
            return outcome(error=f"{host}'s TLS certificate isn't valid.")
        return outcome(error=f"Couldn't connect to {host}.")
    except httpx.HTTPError:
        return outcome(error=f"The connection to {host} failed before an answer came.")

    error = None
    if 300 <= status < 400:
        location = answer.headers.get("location")
        error = f"Redirected to {location}. Cron Jobs don't follow redirects." if location else None
    return outcome(status_code=status, ok=200 <= status < 300, error=error, response=kept)


def _read_start(answer: httpx.Response) -> str | None:
    """The first RESPONSE_KEPT characters of the body, without reading the rest."""
    data = b""
    for chunk in answer.iter_bytes():
        data += chunk
        if len(data) >= RESPONSE_KEPT * 4:  # a UTF-8 character is at most 4 bytes
            break
    if not data:
        return None
    return data.decode(answer.encoding or "utf-8", errors="replace")[:RESPONSE_KEPT]
