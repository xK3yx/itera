"""Nothing the guide suggests becomes a link until it has been checked."""
import asyncio
import ipaddress
import json
import logging
import re
import socket

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.pathways import books as library
from app.pathways.verify import verify_many
from app.pathways.service import USER_AGENT

logger = logging.getLogger(__name__)

OPEN, CLOSE = "```books", "```"
MAX_BOOKS = 3
MAX_LINKS = 8
# Stops at "](" so that [url](url) is two links' worth of text, not one broken URL.
_URL = re.compile(r"https?://(?:(?!\]\()[^\s<>\"'`])+")


async def resolve(host: str) -> list[str]:
    found = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return [info[4][0] for info in found]


async def _public_only(request: httpx.Request) -> None:
    """The learner steers what the model writes, so a link must not send the server looking inside its
    own network. Runs for every request, redirects included."""
    try:
        addresses = await resolve(request.url.host)
        public = bool(addresses) and all(ipaddress.ip_address(a.split("%")[0]).is_global for a in addresses)
    except (OSError, ValueError):
        public = False
    if not public:
        raise httpx.ConnectError("not a public address", request=request)


def new_client(**kwargs) -> httpx.AsyncClient:
    return httpx.AsyncClient(headers={"User-Agent": USER_AGENT}, event_hooks={"request": [_public_only]}, **kwargs)


def _trim(url: str) -> str:
    """Drop the punctuation of the sentence around a URL, but keep a path's own brackets."""
    while url and (url[-1] in ".,;:!?*_]}" or (url[-1] == ")" and url.count("(") < url.count(")"))):
        url = url[:-1]
    return url


def _books(block: str) -> list[dict]:
    try:
        items = json.loads(block)
    except ValueError:
        return []
    if isinstance(items, dict):
        items = items.get("books")
    if not isinstance(items, list):
        return []
    return [
        {"title": b["title"].strip(), "author": b["author"].strip()}
        for b in items
        if isinstance(b, dict) and all(isinstance(b.get(k), str) and b[k].strip() for k in ("title", "author"))
    ][:MAX_BOOKS]


def extract(text: str) -> tuple[str, list[str], list[dict]]:
    """(the reply without its books block, the URLs in it, the books from the block)."""
    books: list[dict] = []

    def take(found: re.Match) -> str:
        books.extend(_books(found.group(1)))
        return ""

    # An unclosed block (a cut-off reply) is removed too.
    reply = re.sub(rf"{OPEN}(.*?)(?:{CLOSE}|\Z)", take, text, flags=re.DOTALL).strip()
    urls = list(dict.fromkeys(filter(None, map(_trim, _URL.findall(reply)))))
    return reply, urls, books[:MAX_BOOKS]


class StreamFilter:
    """Passes tokens through, holding the books block back, however it is split across tokens."""

    def __init__(self):
        self.pending, self.hidden = "", False

    def feed(self, chunk: str) -> str:
        self.pending += chunk
        out = ""
        while True:
            fence = CLOSE if self.hidden else OPEN
            at = self.pending.find(fence)
            if at < 0:
                break
            if not self.hidden:
                out += self.pending[:at]
            self.pending = self.pending[at + len(fence):]
            self.hidden = not self.hidden
        # Keep back whatever could still turn into the fence.
        keep = next((n for n in range(len(fence) - 1, 0, -1) if self.pending.endswith(fence[:n])), 0)
        if not self.hidden:
            out += self.pending[:len(self.pending) - keep]
        self.pending = self.pending[len(self.pending) - keep:]
        return out

    def flush(self) -> str:
        rest, self.pending = "" if self.hidden else self.pending, ""
        return rest


def unchecked(urls: list[str], books: list[dict]) -> dict:
    return {"links": [{"url": u, "verified": False} for u in urls],
            "books": [{**b, "verified": False} for b in books]}


async def check(urls: list[str], books: list[dict], client: httpx.AsyncClient, db: AsyncSession,
                own: list[dict] = ()) -> dict:
    """{links: [{url, verified}], books: [{title, author, verified, url?}]}. The caller commits.

    `own` is the pathway's books: one of those needs no lookup."""
    result = unchecked(urls, books)
    ok = await verify_many(urls[:MAX_LINKS], client, db)
    for link in result["links"]:
        link["verified"] = ok.get(link["url"], False)
    async def confirm(book: dict) -> dict | None:
        return library.own_book(book, own) or await library._confirm(book, client)

    records = await asyncio.gather(*map(confirm, books), return_exceptions=True)
    for book, record in zip(result["books"], records):
        if isinstance(record, BaseException):
            logger.warning("[Guide] Open Library lookup failed: %r", record)
        elif record:
            book.update(verified=True, url=record["url"])
    return result
