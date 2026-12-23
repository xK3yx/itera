"""The address behind proxies: a made-up X-Forwarded-For must not give anyone a fresh limit."""
import inspect

import pytest
import uvicorn
from starlette.requests import Request

from app import bootstrap
from app.client_address import client_address
from app.config import Settings, get_settings
from tests.test_pathways_api import _finish, env  # noqa: F401  (env is a fixture)
from tests.test_usage import limits  # noqa: F401  (fixture)


def _request(*forwarded, peer="10.0.0.9"):
    return Request({"type": "http", "client": (peer, 5000),
                    "headers": [(b"x-forwarded-for", value.encode()) for value in forwarded]})


@pytest.mark.parametrize("hops, forwarded, expected", [
    (0, ["1.1.1.1"], "10.0.0.9"),                          # no proxy: the header is ignored
    (1, ["203.0.113.7"], "203.0.113.7"),                   # what our proxy added
    (1, ["6.6.6.6, 203.0.113.7"], "203.0.113.7"),          # anything to the left of it was sent by the visitor
    (1, ["6.6.6.6", "203.0.113.7"], "203.0.113.7"),        # the same, as two header lines
    (2, ["6.6.6.6, 203.0.113.7, 172.18.0.1"], "203.0.113.7"),
    (1, [], "10.0.0.9"),                                   # no header
    (2, ["6.6.6.6"], "10.0.0.9"),                          # fewer entries than proxies
    (1, [" "], "10.0.0.9"),
])
def test_the_address_is_read_from_the_right(monkeypatch, hops, forwarded, expected):
    monkeypatch.setattr(get_settings(), "proxy_hops", hops)
    assert client_address(_request(*forwarded)) == expected


def test_no_proxies_are_trusted_by_default():
    assert Settings.model_fields["proxy_hops"].default == 0


def test_the_server_leaves_the_forwarded_header_alone(monkeypatch):
    # uvicorn would otherwise rewrite the connection's address from it on its own.
    asked = {}
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: asked.update(kwargs))
    bootstrap._serve()
    assert asked["proxy_headers"] is False


async def test_a_made_up_header_gives_no_fresh_limit(env, limits, monkeypatch):  # noqa: F811
    monkeypatch.setattr(limits, "proxy_hops", 1)

    async def make(made_up):
        res = await env.client.post("/api/pathways/", json={"text": "watercolour painting"},
                                    headers={"X-Forwarded-For": f"{made_up}, 203.0.113.7"})  # as nginx sends it
        await _finish()
        return res.status_code

    assert [await make(f"6.6.6.{n}") for n in range(3)] == [201, 201, 429]
