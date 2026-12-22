# Phase 3 progress

Branch `phase3/progress-guide` (from `rebuild` at `1f27052`). Updated 2026-12-22, end of session C: stopped at the owner STOP, no PR yet.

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

## Next: the owner's go / no-go

On go: PR `phase3/progress-guide` -> `rebuild`, `feat: recall, review box, journal and guide`, with the figures
below. The CI change has not run yet: the workflow only runs on pull requests and `main`.

To run the Postgres tests again:
`docker run -d --rm -e POSTGRES_PASSWORD=test -e POSTGRES_DB=itera_test -p 127.0.0.1:55439:5432 postgres:15-alpine`,
then `TEST_POSTGRES_URL=postgresql+asyncpg://postgres:test@127.0.0.1:55439/itera_test` (its `public` schema is dropped).

## Session C (Task 9)

443 backend tests pass with `TEST_POSTGRES_URL`. Commits after session B:

| Commit | What |
|---|---|
| `58935e9` | The guide is told each step's resources and problem sets |
| `4801059` | `llm_call_logs` keeps metrics only for feedback and guide calls; migration `l8m9n0o1p2q3` clears old rows |
| `119cdc8` | Stored problem sets have `name`, not `title`: `58935e9` would have failed on any real pathway |
| `10d107b` | The guide is told not to describe what is inside a problem set (the one gate fix round) |
| `45f4c88` | `scripts/e2e_progress.py`, and recall, feedback and guide timings in `scripts/bench.py` |
| `be644df` | Review: problem-set ticks moved to other sets when the link sweep dropped a dead one |
| `b672c19` | Review: failed feedback and guide calls quoted the learner in server logs; `[url](url)` parsing |

End-to-end on docker compose (fresh volume, real Groq, CS50P and a generated data analyst pathway): every gate
passed, including the no-key run. Feedback median 0.5 s. Guide replies 0.3 to 1.1 s. Log rows with text: 0 of 29.
Bench p50: recall save 57 ms, feedback 510 ms, guide 473 ms, generated pathway 26 s (one run).

"I keep missing step 2, Conditionals": all eight replies (two before `10d107b`, six after) named only Problem Set 1,
which is step 2's. Before `10d107b` both replies invented its exercises ("Mario", "Cash", "Credit").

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

- The guide can still describe what it cannot see: in the last run it said the data analyst's playlist
  description has self-check questions. Only links and books are checked, not claims.
- A reply is not saved if the learner disconnects while it streams.
- With "include my notes" off, earlier replies that quoted notes are still sent as chat history.
- A second guide question sent while the first reply is still streaming gets the same order number as that
  reply, so the saved conversation reads out of turn (review, minor).
- Link checking has no size or total-time limit, and resolves DNS apart from the connection. The guide lets a
  learner steer which URLs are fetched: fix before public hosting (review, minor).
- Guide URLs are kept in `link_checks` and logged when they fail; one could carry words from the learner's
  notes (review, minor).
