"""Whose request this is, as a network address."""
from fastapi import Request

from app.config import get_settings


def client_address(request: Request) -> str:
    """With PROXY_HOPS trusted proxies, the address that many places from the right of X-Forwarded-For:
    each proxy adds one there, and anything further left came from the visitor."""
    hops = get_settings().proxy_hops
    if hops > 0:
        parts = [part.strip() for header in request.headers.getlist("x-forwarded-for")
                 for part in header.split(",") if part.strip()]
        if len(parts) >= hops:
            return parts[-hops]
    return request.client.host if request.client else ""
