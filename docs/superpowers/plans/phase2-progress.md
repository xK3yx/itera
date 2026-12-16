# Phase 2 progress

Branch `phase2/pathway-engine` (from `rebuild` at `15cbeb3`). Updated 2026-12-16. No PR yet.

## Done

| Task | Commit | Backend tests after |
|---|---|---|
| 1 Data model, old roadmap code removed | `2fd8dd5` | 78 |
| 2 Catalogue schema and startup sync | `1ccb91f` | 85 |
| 3 Link verification | `f6192be` | 103 |
| 4 Matcher | `033e88b` | 134 |
| 5 Practice map and books | `4a848fb` | 150 |
| 5b Formal routes | `f1167e6` | 158 |

Next: Task 6 (anchored builder). Task 10 and Task 11 are owner STOPs. The final
whole-branch review has not run; it belongs before the PR.

## Checked outside the unit tests

- The migration on a throwaway Postgres 15 holding phase-1 rows: users and sessions kept, old tables gone,
  and the new tables match the models. The owner's Docker volume was not touched.
- The backend image built, migrated an empty database, loaded the catalogue and answered `/health`.
  `docker compose up` itself was not run, so the owner's image and volume stay on phase 1.
- Matcher and book proposals against the real Groq model, verification against real URLs, books against
  the real Open Library. There is no full pathway run yet: the builders are Tasks 6 and 7.

## Where the plan was changed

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

## Watch in Tasks 6 to 9

- **Anchored < 2 s:** a cold Open Library lookup took 2.7 s. An anchored course with readings and no cached
  books would miss the target. Options: a shorter timeout there, or fetch books after the steps.
- **One `AsyncSession` cannot be used concurrently.** Task 7 fills steps in parallel, so verification needs a
  lock or a session per step.
- **LLM reading links are fetched by the server.** Task 7 should require https and refuse local or private hosts.
- `verify_many` and `find_books` do not commit; the caller does.
- A timeout or HTTP 429 is stored as dead for 7 days (as the plan says).
- The match and book-proposal calls are not written to `llm_call_logs` (no session is passed).
- `match_course` expects the background separately. "machine learning, I know Python" typed into one box
  relies on the LLM stage.

## Deferred

- The catalogue, practice map and formal routes are two-entry placeholders until Task 10. The placeholder
  courses have no readings, so anchored pathways will show no books yet.
- README and the frontend still describe and call the removed roadmap endpoints (allowed on `rebuild`).
