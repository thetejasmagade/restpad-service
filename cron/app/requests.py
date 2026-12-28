"""Checks on what a Cron Job will send: its URL, headers and body."""

import ipaddress
import re
from urllib.parse import urlsplit

from .responses import bad_request

METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD")
MAX_URL = 2048
MAX_HEADERS = 20
MAX_HEADER_NAME = 100
MAX_HEADER_VALUE = 2000
MAX_BODY = 10_000

# Set by the HTTP client from the request itself, or about the connection.
_RESERVED_HEADERS = {
    "host",
    "content-length",
    "transfer-encoding",
    "connection",
    "keep-alive",
    "upgrade",
    "te",
    "trailer",
    "expect",
}
_HEADER_NAME = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")
_BLOCKED_NAMES = {"localhost", "localhost.localdomain", "metadata.google.internal"}


def blocked_address(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """True for addresses inside a private network or this machine, which a
    Cron Job must never reach."""
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return not address.is_global or address.is_multicast


def check_url(url: str) -> str:
    url = url.strip()
    if len(url) > MAX_URL:
        raise bad_request(f"A URL can be at most {MAX_URL} characters.")
    try:
        parts = urlsplit(url)
        host = parts.hostname
        parts.port  # noqa: B018 - raises ValueError for a port that isn't a number
    except ValueError:
        raise bad_request("This URL isn't valid.") from None
    if parts.scheme not in ("http", "https"):
        raise bad_request("A URL must start with http:// or https://.")
    if not host:
        raise bad_request("This URL has no host, such as example.com.")
    if parts.username or parts.password:
        raise bad_request("Put credentials in a header, not in the URL.")

    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if (
        host.lower().rstrip(".") in _BLOCKED_NAMES
        or host.lower().endswith(".localhost")
        or (address is not None and blocked_address(address))
    ):
        raise bad_request("A Cron Job can only call public addresses on the internet.")
    if address is None and "." not in host:
        raise bad_request("Use the full host name, such as example.com.")
    return url


def check_headers(headers: dict[str, str]) -> dict[str, str]:
    if len(headers) > MAX_HEADERS:
        raise bad_request(f"A Cron Job can send at most {MAX_HEADERS} headers.")
    seen: set[str] = set()
    for name, value in headers.items():
        if not _HEADER_NAME.match(name) or len(name) > MAX_HEADER_NAME:
            raise bad_request(f'"{name}" isn\'t a valid header name.')
        if name.lower() in _RESERVED_HEADERS:
            raise bad_request(f"The {name} header is set for you and can't be changed.")
        if name.lower() in seen:
            raise bad_request(f"The {name} header is there twice.")
        seen.add(name.lower())
        if len(value) > MAX_HEADER_VALUE or "\r" in value or "\n" in value:
            raise bad_request(f"The {name} header's value is too long or has a line break.")
    return headers


def check_body(method: str, body: str | None) -> str | None:
    if body is None or body == "":
        return None
    if method in ("GET", "HEAD"):
        raise bad_request(f"A {method} request can't have a body.")
    if len(body) > MAX_BODY:
        raise bad_request(f"A body can be at most {MAX_BODY:,} characters.")
    return body
