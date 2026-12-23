#!/usr/bin/env python3
"""Check a hosted Itera from the outside. Standard library only.

    python scripts/smoke_public.py <site-url> <api-url>
    python scripts/smoke_public.py https://itera.vercel.app https://itera-api.onrender.com

It makes one throwaway account with one course pathway, which needs no AI. `--check-sign-in-limit`
also proves that a visitor cannot get fresh sign-in tries with made-up address headers; it uses 11
of this computer's 50 sign-in tries for the hour.
"""

from __future__ import annotations

import json
import secrets
import sys
import time
import urllib.error
import urllib.request

WAKE_SECONDS = 180
BUILD_SECONDS = 180
PAUSE = 2
COURSE = "python"  # a catalogue course, so nothing is asked of the AI
TRIES = 11  # one more than the sign-in limit for one email from one address


def call(url: str, body: dict | None = None, headers: dict | None = None, method: str | None = None,
         timeout: int = 90):
    """(status, headers, body bytes). An HTTP error status is returned, not raised."""
    request = urllib.request.Request(
        url,
        data=None if body is None else json.dumps(body).encode(),
        method=method or ("GET" if body is None else "POST"),
        headers={"Content-Type": "application/json", "User-Agent": "itera-smoke", **(headers or {})},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read()


def step(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'ok  ' if ok else 'FAIL'} {name}{f' ({detail})' if detail else ''}", flush=True)
    if not ok:
        raise SystemExit(1)


def json_of(name: str, response: tuple, expected: int = 200):
    status, _, body = response
    step(name, status == expected,
         f"HTTP {status}" + ("" if status == expected else f" {body[:200]!r}"))
    return json.loads(body)


def wake(api: str) -> None:
    started = time.monotonic()
    while True:
        try:
            status, _, body = call(f"{api}/health", timeout=30)
            # A host may answer 200 with its own "starting" page: wait for the API itself.
            if status == 200 and b'"healthy"' not in body:
                status = 0
        except OSError:
            status = 0
        waited = time.monotonic() - started
        if status == 200:
            return step("API health", True, f"answered after {waited:.0f}s")
        if waited > WAKE_SECONDS:
            return step("API health", False, f"no answer in {WAKE_SECONDS}s, last status {status}")
        time.sleep(PAUSE)


def check_site(web: str, api: str) -> None:
    for name, path in (("site opens", "/"), ("deep link opens", "/pathways")):
        status, _, body = call(web + path)
        step(name, status == 200 and b'id="root"' in body, f"HTTP {status}")

    status, headers, _ = call(f"{api}/health", headers={"Origin": web})
    allowed = headers.get("access-control-allow-origin")
    step("API accepts the site's address (CORS)", status == 200 and allowed == web, f"allows {allowed!r}")
    status, headers, _ = call(f"{api}/api/pathways/", method="OPTIONS", headers={
        "Origin": web, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type"})
    step("API accepts the site's requests (CORS preflight)",
         status == 200 and headers.get("access-control-allow-origin") == web, f"HTTP {status}")


def check_learner(api: str) -> None:
    name = f"smoke-{secrets.token_hex(6)}"
    account = {"email": f"{name}@example.com", "username": name, "password": secrets.token_urlsafe(24)}
    token = json_of("sign up", call(f"{api}/api/v1/auth/register", account), 201)["access_token"]
    signed = {"Authorization": f"Bearer {token}"}

    pid = json_of("create a course pathway", call(f"{api}/api/pathways/", {"text": COURSE}, signed), 201)["id"]
    started = time.monotonic()
    while True:
        status, _, body = call(f"{api}/api/pathways/{pid}", headers=signed)
        pathway = json.loads(body) if status == 200 else {}
        if pathway.get("status") not in (None, "building") or time.monotonic() - started > BUILD_SECONDS:
            break
        time.sleep(PAUSE)
    step("pathway is built from a course",
         pathway.get("status") == "ready" and pathway.get("kind") == "anchored",
         f"{pathway.get('status')}, {pathway.get('kind')}, {len(pathway.get('steps', []))} steps")

    with_task = next((s for s in pathway["steps"] if s["problem_sets"]), None)
    step("a step has something to tick", with_task is not None)
    progress = f"{api}/api/progress/pathways/{pid}"
    json_of("tick a task", call(f"{progress}/steps/{with_task['id']}/checks", {"done": [0]}, signed, "PUT"))
    read = json_of("read progress", call(progress, headers=signed))
    step("the tick is read back", read["steps"][with_task["id"]]["checks"] == [0])


def check_sign_in_limit(api: str) -> None:
    """Wrong passwords for an address nobody has, each try claiming to come from somewhere else."""
    wrong = {"email": f"nobody-{secrets.token_hex(6)}@example.com", "password": "not-the-password"}
    forged = ["X-Forwarded-For", "CF-Connecting-IP"]
    statuses = []
    while len(statuses) < TRIES:
        fake = f"203.0.113.{len(statuses) + 1}"
        status = call(f"{api}/api/v1/auth/login", wrong, {name: fake for name in forged})[0]
        if status == 403 and "CF-Connecting-IP" in forged:
            forged.remove("CF-Connecting-IP")  # the host's edge refuses it outright; try the other alone
            continue
        statuses.append(status)
    step("sign-in limit holds against made-up address headers", statuses[-1] == 429,
         f"statuses seen: {sorted(set(statuses))}")


def main(argv: list[str]) -> None:
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 2:
        raise SystemExit(__doc__)
    web, api = (a.rstrip("/") for a in args)
    wake(api)
    check_site(web, api)
    check_learner(api)
    if "--check-sign-in-limit" in argv:
        check_sign_in_limit(api)
    print("All checks passed.")


if __name__ == "__main__":
    main(sys.argv[1:])
