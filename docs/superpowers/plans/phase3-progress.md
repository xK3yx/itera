# Phase 3 progress

Branch `phase3/progress-guide` (from `rebuild` at `1f27052`). Updated 2026-12-22, end of session A.

## Done

| Task | Commit | Backend tests after |
|---|---|---|
| 1 Progress data model and migration `j6k7l8m9n0o1` | `8150e1b` | 354 |
| 2 Leitner rules | `e888836` | 369 + 1 skipped |
| 3 Recall and step progress API | `48bd615` | 383 + 1 skipped |
| 4 AI feedback | `40130c8` | 394 (with `TEST_POSTGRES_URL`) |

Baseline before Task 1 was 349. No PR yet; the owner STOP is in Task 9.

## Next: session B (Tasks 5 to 8)

- The migration test runs only with `TEST_POSTGRES_URL` set to an **empty throwaway** database (it drops the
  `public` schema). Without it the test is skipped, CI included.
  `docker run -d --rm -e POSTGRES_PASSWORD=test -e POSTGRES_DB=itera_test -p 127.0.0.1:55439:5432 postgres:15-alpine`,
  then `TEST_POSTGRES_URL=postgresql+asyncpg://postgres:test@127.0.0.1:55439/itera_test`.
- Progress routes use `signed_in` and `service.owned_pathway` (`app/routers/progress.py`, `app/progress/service.py`).
- Turning review off leaves existing cards untouched, so Task 6 only has to filter the due list.
- `sessions.pathway_id` exists for the guide. Sessions and their messages cascade with the pathway.

## Where the plan was changed

- **`messages.session_id` now cascades.** The plan only changed `sessions`; deleting a pathway with a guide chat
  would have failed on the messages foreign key.
- **401 without a token:** `get_current_user` answers 403, so progress routes have their own `signed_in`
  dependency. Other routes are unchanged.
- **Steps now carry `id`** in `GET /api/pathways/{id}` and in the build stream. Without it a client can't recall a step.
- **Recall returns 409 unless the pathway is `ready`.** A failed build deletes its steps, and journal entries
  would cascade with them.
- **Review Focus 2 (plan fact was wrong):** `/track` returns 409 for your own pathway, so an owner can't re-track
  it. The test has a second user track it.
- **Learned cards:** only *Missed* brings one back. *Got it* or *Partly* leaves it learned.
- **Feedback grades:** a point listed as both covered and missed counts as missed. JSON with neither list is a
  502 and nothing is saved, instead of "you missed everything".
- **Feedback calls are logged** in `llm_call_logs` (`grade` takes an optional `db`).
- **Test fixture:** `use_insertmanyvalues=False` in `tests/conftest.py`. SQLite returns the patched UUIDs as
  strings, which broke batched inserts in tests only (checked on Postgres).

## Live check (2026-12-22, throwaway Postgres 15, real Groq)

| Recall of "Loops" (4 key points) | Covered | Time |
|---|---|---|
| Honest short explanation, no mention of `range()` | 3 of 4 (all but `range()`) | 1.9 s |
| Wrong explanation (loops confused with functions) | 0 of 4 | 0.6 s |

Recall save took about 20 ms. This is one run per case, not Task 9's gate.

## Deferred

- Two simultaneous *first* recalls of one step would collide on the card's primary key; one gets a 500.
