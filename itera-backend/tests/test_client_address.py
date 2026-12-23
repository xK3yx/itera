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


@pytest.mark.parametrize("address, counted_as", [
    ("2001:db8:1:2:aaaa:bbbb:cccc:dddd", "2001:db8:1:2::/64"),
    ("2001:DB8:1:2::1", "2001:db8:1:2::/64"),       # one visitor, however they write it
    ("2001:db8:1:3::1", "2001:db8:1:3::/64"),       # another network
    ("fe80::1%eth0", "fe80::/64"),
    ("::ffff:203.0.113.7", "203.0.113.7"),          # an IPv4 visitor, not one shared /64 for all of them
    ("203.0.113.7", "203.0.113.7"),
    ("testclient", "testclient"),
])
def test_an_ipv6_visitor_is_counted_by_their_network(monkeypatch, address, counted_as):
    monkeypatch.setattr(get_settings(), "proxy_hops", 0)
    assert client_address(_request(peer=address)) == counted_as
    monkeypatch.setattr(get_settings(), "proxy_hops", 1)
    assert client_address(_request(address)) == counted_as


@pytest.mark.asyncio
async def test_another_address_in_the_same_network_gets_no_fresh_limit(env, limits, monkeypatch):  # noqa: F811
    monkeypatch.setattr(limits, "proxy_hops", 1)

    async def post(path, body, address):
        res = await env.client.post(path, json=body, headers={"X-Forwarded-For": address})
        await _finish()
        return res.status_code

    made = [await post("/api/pathways/", {"text": "watercolour painting"}, f"2001:db8::{n}") for n in (1, 2, 3)]
    assert made == [201, 201, 429]

    wrong = {"email": "nobody@example.com", "password": "wrong-password"}
    tries = [await post("/api/v1/auth/login", wrong, f"2001:db8:9::{n:x}") for n in range(1, 12)]
    assert tries == [401] * 10 + [429]


def test_no_proxies_are_trusted_by_default():
    assert Settings.model_fields["proxy_hops"].default == 0


def test_the_server_leaves_the_forwarded_header_alone(monkeypatch):
    # uvicorn would otherwise rewrite the connection's address from it on its own.
    asked = {}
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: asked.update(kwargs))
    bootstrap._serve()
    assert asked["proxy_headers"] is False


@pytest.mark.asyncio
async def test_a_made_up_header_gives_no_fresh_limit(env, limits, monkeypatch):  # noqa: F811
    monkeypatch.setattr(limits, "proxy_hops", 1)

    async def make(made_up):
        res = await env.client.post("/api/pathways/", json={"text": "watercolour painting"},
                                    headers={"X-Forwarded-For": f"{made_up}, 203.0.113.7"})  # as nginx sends it
        await _finish()
        return res.status_code

    assert [await make(f"6.6.6.{n}") for n in range(3)] == [201, 201, 429]


def _from_edge(value, forwarded="198.51.100.1", name=b"cf-connecting-ip"):
    return Request({"type": "http", "client": ("10.0.0.9", 5000),
                    "headers": [(name, value.encode()), (b"x-forwarded-for", forwarded.encode())]})


@pytest.mark.parametrize("value, counted_as", [
    ("203.0.113.7", "203.0.113.7"),
    (" 203.0.113.7 ", "203.0.113.7"),
    ("2001:db8:1:2::1", "2001:db8:1:2::/64"),   # the IPv6 rule applies here too
    ("::ffff:203.0.113.7", "203.0.113.7"),
    ("not-an-address", "198.51.100.1"),         # no usable value: PROXY_HOPS as before
    ("203.0.113.7, 6.6.6.6", "198.51.100.1"),
    ("", "198.51.100.1"),
])
def test_the_configured_header_names_the_visitor(monkeypatch, value, counted_as):
    monkeypatch.setattr(get_settings(), "client_ip_header", "CF-Connecting-IP")
    monkeypatch.setattr(get_settings(), "proxy_hops", 1)
    assert client_address(_from_edge(value)) == counted_as


def test_no_header_is_believed_unless_one_is_configured(monkeypatch):
    monkeypatch.setattr(get_settings(), "proxy_hops", 0)
    assert Settings.model_fields["client_ip_header"].default == ""
    assert client_address(_from_edge("203.0.113.7")) == "10.0.0.9"
