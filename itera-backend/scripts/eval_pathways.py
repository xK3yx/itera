"""Run requests across fields against a running stack and write docs/pathway-eval.md.

    uv run python scripts/eval_pathways.py --base http://localhost:8000

Needs the stack to have a Groq key (and ideally a YouTube key). Every link in every pathway is
fetched again from here, and every book is looked up on Open Library.
"""
import argparse
import asyncio
import json
import os
import re
import sys
import time
from datetime import date
from pathlib import Path

import httpx

# Only pure helpers and the link check are used, but the app's settings insist on a database URL.
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://unused:unused@localhost/unused")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings  # noqa: E402
from app.pathways.verify import _fetch  # noqa: E402
from app.services.resource_search import languages_in  # noqa: E402

REPORT = Path(__file__).resolve().parents[2] / "docs" / "pathway-eval.md"
ANCHORED_S, FIRST_STEP_S, R2_HOURS = 2.0, 10.0, 143

REQUESTS = [(name, expect, {"text": name}) for name, expect in (
    ("Python", "anchored"), ("web development", "anchored"), ("machine learning, I know Python", "anchored"),
    ("calculus", "anchored"), ("linear algebra", "anchored"), ("music theory for guitar", "generated"),
    ("Spanish", "generated"), ("bookkeeping", "generated"), ("investing basics", "anchored"),
    ("creative writing", "anchored"), ("physics", "anchored"), ("watercolour painting", "generated"),
    ("public speaking", "generated"), ("chess openings", "generated"), ("3D animation in Blender", "generated"),
)] + [
    ("R1", "generated", {"text": "cybersecurity engineer using Python",
                         "background": "I work as a backend developer (Python, Django, SQL)", "hours_per_week": 12}),
    ("R2", "generated", {"text": "data analyst", "background": "career switcher, no programming yet",
                         "hours_per_week": 5, "weeks": 26}),
]

# ---------- Judging ----------

_TAUGHT = re.compile(
    r"\bpython (?:basics|fundamentals|syntax)\b"
    r"|\b(?:basics|fundamentals|introduction|intro|getting started)(?: of| to| with)? python\b"
    r"|\bdjango\b|\bflask\b|\bsql\b", re.IGNORECASE)
_BASICS = re.compile(
    r"\bpython (?:basics|fundamentals|syntax)\b"
    r"|\b(?:basics|fundamentals|introduction|intro|getting started)(?: of| to| with)? python\b", re.IGNORECASE)
_BARE_C = re.compile(r"\b(?:[Ii]n|[Ff]or|[Ww]ith|[Uu]sing) C(?![\w+#'.-])|(?<![\w+#.-])C (?:pointers|memory|basics|syntax)\b")


def _texts(step: dict) -> list[str]:
    return [step["title"], step["goal"], *step["key_points"]]


def _urls(result: dict) -> list[str]:
    return [r["url"] for s in result["steps"] for r in [*s["resources"], *s["problem_sets"]] if "url" in r]


def _built(result: dict) -> tuple[str, bool, str]:
    ok = result["status"] == "ready" and bool(result["steps"])
    return "the pathway was built", ok, "" if ok else str(result["error"] or result["status"])


def judge_r1(result: dict) -> list[tuple[str, bool, str]]:
    """(rule, passed, what was found). A step teaches something if its title names it."""
    taught, languages = [], []
    # Owner decision, 2026-12-16: the learner's own languages may be named, as Q2 allows.
    allowed = {"python"} | languages_in(result.get("body", {}).get("background") or "")
    for step in result["steps"]:
        title = _TAUGHT.search(step["title"])
        basics = next((m for m in map(_BASICS.search, _texts(step)[1:]) if m), None)
        if title or basics:
            taught.append(f"\"{step['title']}\" ({(title or basics).group(0)})")
        for text in _texts(step):
            named = languages_in(text) | ({"c"} if _BARE_C.search(text) else set())
            if named - allowed:
                languages.append(f"\"{text}\" ({', '.join(sorted(named - allowed))})")
    urls = _urls(result)
    repeated = sorted({u for u in urls if urls.count(u) > 1})
    return [
        _built(result),
        ("teaches no Python basics, Django, Flask or SQL", not taught, "; ".join(taught)),
        ("names no language other than Python or one in the background", not languages, "; ".join(languages)),
        ("no URL repeats", not repeated, ", ".join(repeated)),
    ]


def judge_r2(result: dict) -> list[tuple[str, bool, str]]:
    total = sum(s["hours"] for s in result["steps"])
    ok = total <= R2_HOURS or bool(result["budget_note"])
    said = result["budget_note"] or "no budget note"
    return [_built(result), (f"at most {R2_HOURS} hours, or it says so", ok, f"{total:g} hours, {said}")]


def problems(result: dict) -> list[str]:
    """What this request did that the plan does not allow."""
    if result["status"] != "ready":
        return [f"failed: {result['error'] or result['status']}"]
    out = []
    if result["kind"] != result["expect"]:
        out.append(f"expected {result['expect']}, got {result['kind']}")
    if result["expect"] == "anchored":
        if result["all_steps_s"] >= ANCHORED_S:
            out.append(f"all steps took {result['all_steps_s']:.1f} s (limit {ANCHORED_S:g} s)")
    elif result["first_step_s"] >= FIRST_STEP_S:
        out.append(f"first step took {result['first_step_s']:.1f} s (limit {FIRST_STEP_S:g} s)")
    if result["dead"]:
        out.append(f"{len(result['dead'])} dead link(s): {', '.join(result['dead'])}")
    if result["unconfirmed"]:
        out.append(f"unconfirmed book(s): {', '.join(result['unconfirmed'])}")
    return out


# ---------- Report ----------

def _cell(text) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _rules(name: str, result: dict, rules) -> list[str]:
    verdict = "PASS" if all(ok for _, ok, _ in rules) else "FAIL"
    body = json.dumps(result.get("body", {}))
    out = [f"## {name}: {verdict}", "", f"Request: `{body}`", "", "| Rule | Result | Found |", "|---|---|---|"]
    out += [f"| {rule} | {'PASS' if ok else 'FAIL'} | {_cell(found)} |" for rule, ok, found in rules]
    return out + [""]


def _section(result: dict) -> list[str]:
    course = f", course `{result['course_id']}`" if result["course_id"] else ""
    total = sum(s["hours"] for s in result["steps"])
    out = [f"## {result['name']}", "",
           f"{result['kind']}{course}; {len(result['steps'])} steps, {total:g} hours; first step "
           f"{result['first_step_s']:.2f} s, all steps {result['all_steps_s']:.2f} s, done {result['done_s']:.2f} s.", ""]
    if result["budget_note"]:
        out += [f"Budget note: {result['budget_note']}", ""]
    if result["steps"]:
        out += ["| # | Step | Links | Problem sets |", "|---|---|---|---|"]
        out += [f"| {n} | {_cell(s['title'])} | {len(s['resources'])} | {len(s['problem_sets'])} |"
                for n, s in enumerate(result["steps"], 1)]
        out.append("")
    books = "; ".join(f"{b['title']} ({', '.join(b.get('authors') or []) or 'unknown'})" for b in result["books"])
    practice = sorted({r["title"] for s in result["steps"] for r in s["resources"] if r.get("kind") == "practice"})
    out += [f"- Books: {books or 'none'}", f"- Practice: {', '.join(practice) or 'none'}",
            f"- Dead links: {len(result['dead'])}" + (f" ({', '.join(result['dead'])})" if result["dead"] else "")]
    return out + [""]


def render(results: list[dict], today: str) -> str:
    by_name = {r["name"]: r for r in results}
    out = [f"# Pathway eval, {today}", "",
           "Generated by `itera-backend/scripts/eval_pathways.py` against a fresh database, one request at a time.", ""]
    for name, judge in (("R1", judge_r1), ("R2", judge_r2)):
        if name in by_name:
            out += _rules(name, by_name[name], judge(by_name[name]))
    out += ["## Summary", "",
            "| Request | Kind | Course | Steps | Steps with a link | First step | All steps | Result |",
            "|---|---|---|---|---|---|---|---|"]
    for r in results:
        linked = sum(bool(s["resources"] or s["problem_sets"]) for s in r["steps"])
        found = problems(r)
        out.append(f"| {r['name']} | {r['kind']} | {r['course_id'] or '-'} | {len(r['steps'])} | {linked} | "
                   f"{r['first_step_s']:.2f} s | {r['all_steps_s']:.2f} s | "
                   f"{_cell('PASS' if not found else 'FAIL: ' + '; '.join(found))} |")
    out.append("")
    for result in results:
        out += _section(result)
    return "\n".join(out)


# ---------- Running ----------

def build(client: httpx.Client, name: str, expect: str, body: dict) -> dict:
    result = {"name": name, "expect": expect, "body": body, "kind": "-", "status": "failed", "course_id": None,
              "steps": [], "books": [], "budget_note": None, "first_step_s": 0.0, "all_steps_s": 0.0,
              "done_s": 0.0, "dead": [], "unconfirmed": [], "error": None}
    start = time.perf_counter()
    response = client.post("/api/pathways/", json=body)
    if response.status_code != 201:
        result["error"] = f"HTTP {response.status_code}: {response.text[:200]}"
        return result
    pid = response.json()["id"]
    with client.stream("GET", f"/api/pathways/{pid}/stream") as stream:
        for line in stream.iter_lines():
            if not line.startswith("data: "):
                continue
            kind, now = json.loads(line[6:])["type"], time.perf_counter() - start
            if kind == "step":
                result["first_step_s"] = result["first_step_s"] or now
                result["all_steps_s"] = now
            if kind in ("done", "failed"):
                result["done_s"] = now
                break
    saved = client.get(f"/api/pathways/{pid}").json()
    result.update({k: saved[k] for k in ("kind", "status", "course_id", "steps", "books", "budget_note", "error")})
    result["extra_urls"] = [c["url"] for c in [*(saved["before_you_start"] or []), saved["next_course"]]
                            if c and c.get("url")]
    result["extra_urls"] += [s["url"] for s in (saved["formal_route"] or {}).get("sources", [])]
    return result


async def check(results: list[dict]) -> None:
    """Fill in dead links and unconfirmed books."""
    # Wikimedia wants a contact, or it throttles the checker and good links look dead.
    agent = f"Itera/1.0 ({get_settings().wikipedia_contact}) pathway eval"
    limit, seen = asyncio.Semaphore(3), {}

    async with httpx.AsyncClient(headers={"User-Agent": agent}) as client:
        async def alive(url):
            async with limit:
                for wait in (15, 45, None):
                    ok, status = await _fetch(url, client)
                    if status != 429 or wait is None:
                        return url, ok
                    await asyncio.sleep(wait)

        async def real(book):
            try:
                reply = await client.get(f"https://openlibrary.org{book['work_key']}.json", timeout=20,
                                         follow_redirects=True)
                return reply.is_success and bool(reply.json().get("title"))
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                return False

        for result in results:
            urls = [*_urls(result), *(b["url"] for b in result["books"]), *result.get("extra_urls", [])]
            seen.update(await asyncio.gather(*(alive(u) for u in dict.fromkeys(urls) if u not in seen)))
            result["dead"] = [u for u in dict.fromkeys(urls) if not seen[u]]
            result["unconfirmed"] = [b["title"] for b in result["books"] if not await real(b)]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate the pathway engine against a running stack.")
    parser.add_argument("--base", default="http://localhost:8000")
    parser.add_argument("--out", type=Path, default=REPORT)
    parser.add_argument("--raw", type=Path, help="also save the results as JSON")
    parser.add_argument("--pause", type=float, default=30.0, help="seconds after a generated build (LLM rate limit)")
    args = parser.parse_args(argv)
    results = []
    with httpx.Client(base_url=args.base, timeout=600) as client:
        for name, expect, body in REQUESTS:
            result = build(client, name, expect, body)
            results.append(result)
            print(f"{name}: {result['kind']} {result['status']} first {result['first_step_s']:.1f}s", flush=True)
            if result["kind"] == "generated":
                time.sleep(args.pause)
    asyncio.run(check(results))
    if args.raw:
        args.raw.write_text(json.dumps(results, indent=1, default=str), encoding="utf-8")
    args.out.write_text(render(results, date.today().isoformat()) + "\n", encoding="utf-8", newline="\n")
    failed = [r["name"] for r in results if problems(r)]
    failed += [f"{n} rules" for n, judge in (("R1", judge_r1), ("R2", judge_r2))
               if not all(ok for _, ok, _ in judge(next(r for r in results if r["name"] == n)))]
    print(f"report: {args.out}\nfailing: {', '.join(failed) or 'nothing'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
