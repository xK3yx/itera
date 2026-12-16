# Phase 2 progress

Branch `phase2/pathway-engine` (from `rebuild` at `15cbeb3`). Updated 2026-12-16, after part B. No PR yet.

## Done

| Task | Commit | Backend tests after |
|---|---|---|
| 1 Data model, old roadmap code removed | `2fd8dd5` | 78 |
| 2 Catalogue schema and startup sync | `1ccb91f` | 85 |
| 3 Link verification | `f6192be` | 103 |
| 4 Matcher | `033e88b` | 134 |
| 5 Practice map and books | `4a848fb` | 150 |
| 5b Formal routes | `f1167e6` | 158 |
| 6 Anchored builder | `c956706` | 173 |
| 7 Generated builder | `8030064` | 195 |
| 8 Service, API, SSE, claim, track | `7b41468` | 213 |
| 9 Daily job | `2a96d02` | 229 |
| Fix: empty outlines, slow first step | `dd6d041` | 233 |

Next: Task 10 (catalogue draft, **owner STOP**), then Task 11 (eval, **owner STOP**, PR). The final
whole-branch review has not run; it belongs before the PR.

## Owner to confirm

- **Q2 when no language is named.** It applies only when the request, goal or background names a programming
  language. Read literally, the plan would strip Python and SQL steps from R2's "data analyst" and fail the build.

## End-to-end run (part B)

The real image on a throwaway Postgres 15, real Groq, YouTube and Open Library. The catalogue was the
placeholder plus one reading on CS50P.

| Request | Kind | First step | All done | Notes |
|---|---|---|---|---|
| Learn Python | anchored | 0.07 s | 0.07 s | also right after a restart |
| Learn Python, book cache emptied | anchored | 0.04 s | 1.09 s | books arrived after the steps |
| data analyst, 26 weeks x 5 h (R2) | generated | 6.45 s | 10.2 s | 120 h of 130; includes Python and SQL |
| law | generated | 15.95 s, then **7.18 s** | 10.4 s | before and after the fix |
| watercolour painting | generated | **4.58 s** | 13.1 s | no links at all, see below |
| cybersecurity with Python (R1) | generated | 6.72 s, then **10.71 s** | 12.2 s | over the 10 s target by 0.7 s on the second run |

Claim, track, list and delete were also run against Postgres. No repeated link in any pathway, no API key in
the logs, the owner's Docker volume untouched.

- **The YouTube search quota for 2026-12-16 is used up**, largely by these runs. YouTube has a separate daily
  limit on searches, and each generated step uses one or two, so it limits how many pathways get videos.
- **Watercolour had no links:** with no videos, only the model's reading links are left, and many are made up
  (42 checks returned 404 across the runs). They were dropped as designed, so the steps show key points only.
- **R1 titles** include "Web Application Security ... in Django". It teaches security, not Django, but Task 11's
  rule "no step teaches Django" needs that judgement.

## Where the plan was changed (part A)

- **YouTube soft-404 (spec fact was wrong):** YouTube translates "Video unavailable" to the viewer's location,
  so the plan's two English strings caught nothing on the owner's PC. The untranslated
  `"playabilityStatus":{"status":"ERROR"` marker is matched too.
- **Fuzzy matching:** `token_set_ratio >= 90` alone scores 100 for any contained tag, which would anchor
  "cybersecurity engineer using Python" to CS50P (against R1). It now also needs two thirds of the words of
  each phrase to appear in the other. Formal routes use the same rule.
- **Prerequisites:** met by the course id, title, aliases or tags as whole words, and not after
  "no / not / never / without" ("no programming yet").
- **Books:** nothing is cached when Open Library or the proposer failed, or when there was nothing to look up.
  A confirmed catalogue reading keeps its `unit`.
- **Extra column `pathways.budget_note`:** Task 8 returns it, but Task 1 did not list it. `PathwayDraft`
  (Task 6) needs the field too.
- **Also deleted:** `relevance.py`, `refresh_resources.py`, the `kb_concurrency` setting, and their tests.
  The spec's "reuse `fuzzy_match.py`" no longer applies; rapidfuzz replaces it.

## Where the plan was changed (part B)

- **Books never delay an anchored build** (owner decision): the builder reads the cache only; books for catalogue
  readings are warmed at startup and daily. When uncached, the pathway is `ready` first and the stream stays open:
  steps, `books`, `done`. `GET` has `books_pending`.
- **Links are warmed by the same job**, or a cold anchored build would not meet 2 s.
- **Failed checks:** network errors, 429 and 5xx are cached for 1 hour (not 7 days). The sweep removes only
  404, 410 and soft-404 links, so a sweep while offline strips nothing.
- The sweep refreshes links at 6 days and books at 29. Startup marks builds cut off by a restart as failed.
- `GET /api/pathways/{id}` leaves out the request (background, goal), since the link can be shared.
- One outline retry carries every complaint; more than six key points are trimmed.
- A dead unit page falls back to the course page on every affected step, even if that repeats the link.
- Prerequisite and next-course entries with a dead link are left out.
- `httpx` request logging is off: it would print the YouTube key.

## Deferred

- The catalogue, practice map and formal routes are placeholders until Task 10. The committed placeholder has no
  readings or problem sets.
- With the full catalogue, the very first start may verify links inline and miss 2 s until the warm-up finishes.
  Task 11 should time it.
- Anonymous `POST /api/pathways` has no rate limit, and each generated build spends model and YouTube quota.
- Reading links are limited to public https host names; redirects and DNS answers are not checked.
- The match and book-proposal calls are not written to `llm_call_logs`.
- README and the frontend still describe and call the removed roadmap endpoints (allowed on `rebuild`).
