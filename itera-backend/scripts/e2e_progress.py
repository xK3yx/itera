"""Recall, feedback, journal, review and the guide, as a learner meets them, against a running stack.

    uv run python scripts/e2e_progress.py --base http://localhost:8000 --project itera
    uv run python scripts/e2e_progress.py --base http://localhost:8000 --no-keys   # API started without any LLM

`--project` is the docker compose project of the stack. It is used for the two things the API can't do:
moving review cards two boxes' worth of days into the past (the clock override for "due"), and reading
the call log to see that it kept no learner text. Run from the repo root's compose file.
"""
import argparse
import json
import re
import statistics
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench import build  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
R2 = {"text": "data analyst", "background": "career switcher, no programming yet", "hours_per_week": 5, "weeks": 26}
HONEST = ("You call a function by name and pass it arguments in the brackets, like print(\"hi\"). I keep a result "
          "in a variable with =, and an f-string puts the variable inside text using curly braces.")
WRONG = ("A conditional is a kind of loop: it runs the same block of code again and again until a counter gets "
         "to zero, and then the program restarts.")
THIRD = "I know a data analyst cleans data and looks for patterns, but I could not explain the rest of this step."
QUESTION = "I keep missing step 2, Conditionals. What should I read?"
_MARKDOWN_LINK = re.compile(r"\]\((https?://[^\s)]+)")

failed: list[str] = []


def gate(name: str, ok: bool, found: str) -> None:
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {found}")
    if not ok:
        failed.append(name)


def call(c: httpx.Client, method: str, url: str, expect: int = 200, **kwargs):
    res = c.request(method, url, **kwargs)
    if res.status_code != expect:
        raise SystemExit(f"{method} {url} answered {res.status_code}, not {expect}: {res.text}")
    return res.json()


def psql(project: str, sql: str) -> str:
    done = subprocess.run(
        ["docker", "compose", "-p", project, "exec", "-T", "db", "sh", "-c",
         'psql -At -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$0"', sql],
        cwd=REPO, capture_output=True, text=True, check=True)
    return done.stdout.strip()


def sign_up(c: httpx.Client) -> None:
    tag = uuid.uuid4().hex[:8]
    token = call(c, "POST", "/api/v1/auth/register", 201, json={
        "email": f"e2e-{tag}@example.com", "username": f"e2e{tag}", "password": "e2e-password-1"})["access_token"]
    c.headers["Authorization"] = f"Bearer {token}"


def make(anonymous: httpx.Client, c: httpx.Client, body: dict) -> dict:
    """Built signed out, then claimed, as a visitor would."""
    start = time.perf_counter()
    if list(body) == ["text"]:
        pid = build(anonymous, body["text"])[0]
    else:
        pid = call(anonymous, "POST", "/api/pathways/", 201, json=body)["id"]
        with anonymous.stream("GET", f"/api/pathways/{pid}/stream") as stream:
            for line in stream.iter_lines():
                if line.startswith(("event: failed", "event: done")):
                    break
    call(c, "POST", "/api/pathways/claim", json={"ids": [pid]})
    pathway = call(c, "GET", f"/api/pathways/{pid}")
    print(f"\n## {pathway['title']} ({pathway['kind']}, course {pathway['course_id']}, {pathway['status']}, "
          f"{time.perf_counter() - start:.1f} s)")
    for step in pathway["steps"]:
        sets = ", ".join(s["name"] for s in step["problem_sets"]) or "-"
        print(f"  {step['position']}. {step['title']} [problem sets: {sets}]")
    return pathway


def recall(c: httpx.Client, pathway: dict, step: dict, text: str, mark: str) -> dict:
    got = call(c, "POST", f"/api/progress/pathways/{pathway['id']}/steps/{step['id']}/recall", 201,
               json={"text": text, "mark": mark})
    print(f"\n{step['title']}: marked {mark}, box {got['card'] and got['card']['box']}, "
          f"step now {got['step_state']}")
    print(f"  wrote: {text}")
    return got["entry"]


def feedback(c: httpx.Client, step: dict, entry: dict) -> tuple[dict, float]:
    start = time.perf_counter()
    found = call(c, "POST", f"/api/progress/entries/{entry['id']}/feedback")["feedback"]
    took = time.perf_counter() - start
    for label, name in (("covered", "covered"), ("missed", "missed")):
        print(f"  {label}: {'; '.join(step['key_points'][n] for n in found[name]) or '-'}")
    print(f"  advice: {found['advice']}")
    print(f"  ({took:.1f} s)")
    return found, took


def journal(c: httpx.Client) -> None:
    print("\n## Journal")
    for month in call(c, "GET", "/api/progress/journal")["months"]:
        print(f"  {month['month']}")
        for e in month["entries"]:
            print(f"    {e['created_at'][:10]} {e['pathway_title']} / {e['step_title']} ({e['mark']})"
                  f"{', with feedback' if e['feedback'] else ''}")


def due(c: httpx.Client, label: str) -> list:
    got = call(c, "GET", "/api/progress/review/due")
    print(f"\n## Due for review, {label}")
    for card in got["due"]:
        print(f"  {card['pathway_title']} / {card['step_title']} (box {card['box']})")
    if not got["due"]:
        print(f"  nothing (next due {got['next_due_at']})")
    return got["due"]


def ask(c: httpx.Client, pathway: dict, question: str, notes: bool) -> None:
    print(f"\n## Guide on {pathway['title']}, notes {'on' if notes else 'off'}: {question}")
    start, events, first = time.perf_counter(), [], None
    with c.stream("POST", f"/api/guide/pathways/{pathway['id']}",
                  json={"message": question, "include_notes": notes}) as res:
        if res.status_code != 200:
            raise SystemExit(f"the guide answered {res.status_code}: {res.read()}")
        for line in res.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
                first = first or time.perf_counter() - start
    if events[-1]["type"] != "done":
        gate("the guide answers", False, str(events[-1]))
        return
    reply = "".join(e["text"] for e in events if e["type"] == "token").strip()
    print(reply)
    checked = events[-1]
    for link in checked["links"]:
        print(f"  link {'verified    ' if link['verified'] else 'NOT VERIFIED'} {link['url']}")
    for book in checked["books"]:
        print(f"  book {'verified    ' if book['verified'] else 'NOT VERIFIED'} {book['title']}, {book['author']}"
              f" {book.get('url', '')}")
    print(f"  (first words {first:.1f} s, done {time.perf_counter() - start:.1f} s)")
    named = sorted(set(re.findall(r"(?:Problem\s+Set|PSet|Pset)\s*(\d+)", reply, re.IGNORECASE)))
    print(f"  problem-set numbers in the reply: {', '.join(named) or 'none'}")
    verified = {link["url"] for link in checked["links"] if link["verified"]}
    marked_up = [u for u in _MARKDOWN_LINK.findall(reply) if u not in verified]
    gate("no unverified link is written as a link", not marked_up, ", ".join(marked_up) or "none")


def with_llm(c: httpx.Client, anonymous: httpx.Client, project: str) -> None:
    assert call(c, "GET", "/api/guide/available") == {"available": True}, "the stack has no LLM"
    python = make(anonymous, c, {"text": "Python"})
    if python["course_id"] != "cs50p":
        raise SystemExit("STOP: \"Python\" did not anchor to CS50P")
    analyst = make(anonymous, c, R2)
    one, two, first = python["steps"][0], python["steps"][1], analyst["steps"][0]

    print("\n## Recall and feedback")
    honest, t1 = feedback(c, one, recall(c, python, one, HONEST, "got"))
    wrong, t2 = feedback(c, two, recall(c, python, two, WRONG, "missed"))
    _, t3 = feedback(c, first, recall(c, analyst, first, THIRD, "partly"))

    for step in (one, two):
        call(c, "PUT", f"/api/progress/pathways/{python['id']}/steps/{step['id']}/checks", json={"done": [0]})
    states = call(c, "GET", f"/api/progress/pathways/{python['id']}")["steps"]
    print("\nTicked: " + ", ".join(f"{s['problem_sets'][0]['name']} ({states[s['id']]['checks']})" for s in (one, two)))

    journal(c)
    due(c, "today")
    if project:
        psql(project, "UPDATE review_cards SET due_at = due_at - interval '4 days'")
        due(c, "four days later (due dates moved back in the database)")

    ask(c, python, QUESTION, notes=False)
    ask(c, python, QUESTION, notes=True)
    ask(c, analyst, "I have 5 hours this week. What should I do first, and what should I read?", notes=False)

    print("\n## Gate")
    gate("feedback on the honest explanation covers a key point", bool(honest["covered"]),
         f"{len(honest['covered'])} of {len(one['key_points'])}")
    gate("feedback on the wrong explanation misses most points", len(wrong["missed"]) > len(two["key_points"]) / 2,
         f"{len(wrong['missed'])} of {len(two['key_points'])} missed")
    median = statistics.median([t1, t2, t3])
    gate("feedback under 6 s at the median of 3", median < 6, f"{median:.1f} s ({t1:.1f}, {t2:.1f}, {t3:.1f})")
    if project:
        kept = psql(project, "SELECT count(*), count(*) FILTER (WHERE prompt_messages::text <> '[]' OR "
                             "raw_response <> '') FROM llm_call_logs WHERE call_type IN ('guide','recall_feedback')")
        gate("the call log keeps no learner text", kept.endswith("|0"), f"rows|with text = {kept}")


def without_llm(c: httpx.Client, anonymous: httpx.Client) -> None:
    available = call(c, "GET", "/api/guide/available")
    python = make(anonymous, c, {"text": "Python"})
    one = python["steps"][0]
    entry = recall(c, python, one, HONEST, "got")
    journal(c)
    cards = call(c, "GET", "/api/progress/review/due")["due"]
    states = call(c, "GET", f"/api/progress/pathways/{python['id']}")["steps"]
    fb = c.post(f"/api/progress/entries/{entry['id']}/feedback")
    chat = c.post(f"/api/guide/pathways/{python['id']}", json={"message": QUESTION})

    print("\n## Gate (no LLM)")
    gate("recall, journal and review work", states[one["id"]]["box"] == 2 and cards == [],
         f"box {states[one['id']]['box']}, {len(cards)} due today")
    gate("the guide reports unavailable", available == {"available": False} and chat.status_code == 503,
         f"{available}, {chat.status_code} {chat.json()['detail']}")
    gate("feedback says why it can't run", fb.status_code == 503, f"{fb.status_code} {fb.json()['detail']}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--project", default="", help="docker compose project, for the clock override and log check")
    ap.add_argument("--no-keys", action="store_true")
    args = ap.parse_args()

    anonymous = httpx.Client(base_url=args.base, timeout=600)
    c = httpx.Client(base_url=args.base, timeout=600)
    sign_up(c)
    if args.no_keys:
        without_llm(c, anonymous)
    else:
        with_llm(c, anonymous, args.project)
    print(f"\n{'Failed: ' + '; '.join(failed) if failed else 'Every gate passed.'}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
