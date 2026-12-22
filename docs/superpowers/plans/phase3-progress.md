# Phase 3 progress

Branch `phase3/progress-guide` (from `rebuild` at `1f27052`). Updated 2026-12-22, end of session B.

## Done

| Task | Commit | Backend tests after |
|---|---|---|
| 1 Progress data model and migration `j6k7l8m9n0o1` | `8150e1b` | 354 |
| 2 Leitner rules | `e888836` | 369 + 1 skipped |
| 3 Recall and step progress API | `48bd615` | 383 + 1 skipped |
| 4 AI feedback | `40130c8` | 394 (with `TEST_POSTGRES_URL`) |
| Fix: two first recalls at once | `a8c9ad4` | 395 |
| Chore: Postgres service in CI | `d72f452` | 395 |
| 5 Journal | `657f0f5` | 403 |
| 6 Review box API | `5ec0022` | 408 |
| 7 Problem-set checklist | `14596e8` | 416 |
| 8 Guide (+ prompt fix `20ee704`) | `10c7226` | 432 |

Baseline before Task 1 was 349. No PR yet; the owner STOP is in Task 9.

## Next: session C (Task 9)

- Start the throwaway database, then set `TEST_POSTGRES_URL` (the migration and concurrency tests drop its
  `public` schema; without it they are skipped, CI has its own service).
  `docker run -d --rm -e POSTGRES_PASSWORD=test -e POSTGRES_DB=itera_test -p 127.0.0.1:55439:5432 postgres:15-alpine`,
  then `TEST_POSTGRES_URL=postgresql+asyncpg://postgres:test@127.0.0.1:55439/itera_test`.
- An e2e database needs the course catalogue: migrations alone give a *generated* "Python" pathway instead of
  CS50P. `python -m app.bootstrap` loads it, or call `run_migrations()` and `_sync()` from `app.bootstrap`.
- The CI change has not run yet: the workflow only runs on pull requests and `main`.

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

Session B:

- **New migration `k7l8m9n0o1p2`:** `messages.suggestions`, so a reloaded conversation still has its checked
  links and books. The plan had nowhere to keep them.
- **Guide links are fetched only when the host resolves to a public address** (redirects too). The learner can
  steer what the model writes, so an unchecked fetch could probe the server's own network. Private ones are
  marked not verified. At most 8 links per reply are checked.
- **The books block is also held back from the stream,** not only from the saved reply.
- **Model failure mid-stream** sends `{"type": "error", "message"}`; the question stays saved.
- **Checklist import** skips unknown steps and out-of-range numbers instead of answering 422, so one stale
  browser entry doesn't lose the rest.
- **Journal months are UTC months.**

## Live check, guide (2026-12-22, throwaway Postgres 15, real Groq, CS50P)

"I keep missing step 2, Conditionals. What should I read?" (notes off), 3.9 s:

| Suggestion | Marked |
|---|---|
| `cs50.harvard.edu/python/2022/lectures/2/` | not verified (really a 404; the real page is `/weeks/1/`) |
| `docs.python.org/3/tutorial/controlflow.html` | verified |
| `realpython.com/python-conditional-statements/` | verified |
| *Automate the Boring Stuff with Python*, Al Sweigart | verified |

This run used the prompt before `20ee704` changed its one line about books. The prose also told the learner to
do the "Pizza" problem set for conditionals, which is wrong. Only links and books are checked, not claims.

## Deferred

- The guide is not told the pathway's own resources and problem sets, so it can name the wrong ones (above).
- A reply is not saved if the learner disconnects while it streams.
- With "include my notes" off, earlier replies that quoted notes are still sent as chat history.
- `llm_call_logs` rows (guide and feedback) hold the learner's text and are not deleted with the pathway.
