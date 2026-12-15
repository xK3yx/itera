"""Small API benchmark: python scripts/bench.py --base http://localhost:8000

Registers a throwaway user, then prints p50/p95 over several runs for login,
roadmap list and a progress log. The progress log needs a roadmap, which needs
an LLM key; without one that row is skipped.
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


def find_topics(node, out):
    if isinstance(node, dict):
        if "topic_id" in node and node.get("title"):
            out.append((node["topic_id"], node["title"]))
        for v in node.values():
            find_topics(v, out)
    elif isinstance(node, list):
        for v in node:
            find_topics(v, out)
    return out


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
    t = time_calls(lambda i: c.get("/api/v3/roadmaps/", headers=auth).raise_for_status(), args.runs)
    rows.append(("GET  /api/v3/roadmaps/", t, ""))

    gen = c.post("/api/v3/roadmaps/generate", headers=auth,
                 json={"target_role": "Data Analyst", "learning_goal": "Become a data analyst in 6 months"})
    if gen.status_code == 201:
        rm = gen.json()["data"]
        topics = find_topics(rm.get("roadmap_data", rm), [])
        c.post(f"/api/v3/roadmaps/{rm['id']}/enroll", headers=auth).raise_for_status()
        outcomes = []

        def log(i):
            tid, title = topics[i % len(topics)]
            res = c.post(f"/api/v3/roadmaps/{rm['id']}/topics/{tid}/log", headers=auth,
                         json={"log_text": f"Today I studied {title} and practised the main ideas with small exercises."})
            res.raise_for_status()
            outcomes.append("accepted" if res.json().get("accepted") else "rejected")

        t = time_calls(log, args.runs)
        rows.append(("POST progress log", t, f"{outcomes.count('accepted')}/{len(outcomes)} accepted"))
    else:
        rows.append(("POST progress log", [], f"skipped: roadmap generation returned {gen.status_code} (no LLM configured?)"))

    print(f"{'endpoint':28} {'p50 ms':>8} {'p95 ms':>8}  note")
    for name, vals, note in rows:
        if vals:
            print(f"{name:28} {statistics.median(vals):8.0f} {p(vals, 0.95):8.0f}  {note}")
        else:
            print(f"{name:28} {'-':>8} {'-':>8}  {note}")
    print(f"\nThrowaway user left in the database: {email} (there is no admin delete-user endpoint).")


if __name__ == "__main__":
    main()
