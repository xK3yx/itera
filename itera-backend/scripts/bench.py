"""Small API benchmark: python scripts/bench.py --base http://localhost:8000

Registers a throwaway user, then prints p50/p95 for login, anchored pathway builds
and reading a pathway, recall, AI feedback and the guide, and one generated build (the model ones are
skipped without an LLM).
"""
import argparse
import statistics
import time
import uuid

import httpx


def p(values: list[float], q: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, round(q * (len(s) - 1)))]


def time_calls(fn, runs: int) -> list[float]:
    out = []
    for i in range(runs):
        t = time.perf_counter()
        fn(i)
        out.append((time.perf_counter() - t) * 1000)
    return out


def build(c: httpx.Client, text: str) -> tuple[str, float, float]:
    """(pathway id, ms to the first step, ms to done), as a learner watching the stream sees it."""
    start = time.perf_counter()
    res = c.post("/api/pathways/", json={"text": text})
    res.raise_for_status()
    pid, first = res.json()["id"], None
    with c.stream("GET", f"/api/pathways/{pid}/stream") as stream:
        for line in stream.iter_lines():
            if line.startswith("event: failed"):
                raise RuntimeError(f"the pathway for {text!r} failed to build")
            if line.startswith("event: step"):
                first = first or (time.perf_counter() - start) * 1000
            if line.startswith("event: done"):
                break
    return pid, first or 0.0, (time.perf_counter() - start) * 1000


def study(c: httpx.Client, pid: str, auth: dict, runs: int) -> list[tuple[str, list[float], str]]:
    """Recall save, AI feedback and the guide on the learner's own pathway. The last two call the model."""
    c.post("/api/pathways/claim", json={"ids": [pid]}, headers=auth).raise_for_status()
    step = c.get(f"/api/pathways/{pid}").json()["steps"][0]["id"]
    entries = []

    def recall(i: int) -> None:
        res = c.post(f"/api/progress/pathways/{pid}/steps/{step}/recall", headers=auth,
                     json={"text": "I call functions with arguments and keep results in variables.", "mark": "partly"})
        res.raise_for_status()
        entries.append(res.json()["entry"]["id"])

    rows = [("recall saved", time_calls(recall, runs), "no LLM")]
    if not c.get("/api/guide/available").json()["available"]:
        return rows + [("feedback and guide", [], "skipped (no LLM configured)")]

    rows.append(("AI feedback", time_calls(
        lambda i: c.post(f"/api/progress/entries/{entries[i]}/feedback", headers=auth).raise_for_status(), runs),
        "real model"))
    first_words, done = [], []
    for _ in range(runs):
        start, first = time.perf_counter(), None
        with c.stream("POST", f"/api/guide/pathways/{pid}", headers=auth,
                      json={"message": "What should I read for step 1?"}) as res:
            res.raise_for_status()
            for line in res.iter_lines():
                if line.startswith("event: error"):
                    raise RuntimeError("the guide failed")
                if line.startswith("data: "):
                    first = first or (time.perf_counter() - start) * 1000
        first_words.append(first)
        done.append((time.perf_counter() - start) * 1000)
    return rows + [("guide, first words", first_words, "real model"),
                   ("guide, done (links checked)", done, "real model")]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--runs", type=int, default=5)
    args = ap.parse_args()

    c = httpx.Client(base_url=args.base, timeout=300)
    tag = uuid.uuid4().hex[:8]
    email, pw = f"bench-{tag}@example.com", "bench-password-1"
    r = c.post("/api/v1/auth/register", json={"email": email, "username": f"bench{tag}", "password": pw})
    r.raise_for_status()
    auth = {"Authorization": f"Bearer {r.json()['access_token']}"}

    rows = []
    t = time_calls(lambda i: c.post("/api/v1/auth/login", json={"email": email, "password": pw}).raise_for_status(), args.runs)
    rows.append(("POST /api/v1/auth/login", t, ""))

    builds = [build(c, "Python") for _ in range(args.runs)]
    rows.append(("anchored pathway, first step", [first for _, first, _ in builds], "no LLM"))
    rows.append(("anchored pathway, done", [done for _, _, done in builds], "first run fills the link cache"))
    pid = builds[-1][0]
    t = time_calls(lambda i: c.get(f"/api/pathways/{pid}").raise_for_status(), args.runs)
    rows.append(("GET  /api/pathways/{id}", t, ""))

    rows += study(c, pid, auth, args.runs)

    try:
        _, first, done = build(c, "watercolour painting")
        rows.append(("generated pathway, first step", [first], "one run, real model"))
        rows.append(("generated pathway, done", [done], "one run"))
    except (httpx.HTTPStatusError, RuntimeError) as e:
        rows.append(("generated pathway", [], f"skipped: {type(e).__name__} (no LLM configured?)"))

    print(f"{'endpoint':30} {'p50 ms':>8} {'p95 ms':>8}  note")
    for name, vals, note in rows:
        if vals:
            print(f"{name:30} {statistics.median(vals):8.0f} {p(vals, 0.95):8.0f}  {note}")
        else:
            print(f"{name:30} {'-':>8} {'-':>8}  {note}")
    print(f"\nThrowaway user left in the database: {email} (there is no admin delete-user endpoint).")


if __name__ == "__main__":
    main()
