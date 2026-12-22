"""Whose request this is, as a network address."""
from fastapi import Request


def client_address(request: Request) -> str:
    return request.client.host if request.client else ""
