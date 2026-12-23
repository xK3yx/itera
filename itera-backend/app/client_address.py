"""Whose request this is, as a network address."""
from ipaddress import IPv6Address, IPv6Network, ip_address

from fastapi import Request

from app.config import get_settings


def client_address(request: Request) -> str:
    """Who the limits count. An IPv6 visitor is given a whole /64 to pick addresses from, so that is
    what counts; an IPv4 address written as IPv6 is still that one address."""
    address = _address(request)
    try:
        parsed = IPv6Address(address.partition("%")[0])
    except ValueError:
        return address
    if parsed.ipv4_mapped:
        return str(parsed.ipv4_mapped)
    return str(IPv6Network((int(parsed) >> 64 << 64, 64)))


def _address(request: Request) -> str:
    """The CLIENT_IP_HEADER's address when one is configured and it holds one; else by PROXY_HOPS."""
    header = get_settings().client_ip_header
    if header:
        value = request.headers.get(header, "").strip()
        try:
            ip_address(value)
            return value
        except ValueError:
            pass
    return _forwarded(request)


def _forwarded(request: Request) -> str:
    """With PROXY_HOPS trusted proxies, the address that many places from the right of X-Forwarded-For:
    each proxy adds one there, and anything further left came from the visitor."""
    hops = get_settings().proxy_hops
    if hops > 0:
        parts = [part.strip() for header in request.headers.getlist("x-forwarded-for")
                 for part in header.split(",") if part.strip()]
        if len(parts) >= hops:
            return parts[-hops]
    return request.client.host if request.client else ""
