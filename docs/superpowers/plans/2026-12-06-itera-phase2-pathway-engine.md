# Itera Phase 2: Pathway Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use anthropic-skills:lean-plan-execution with superpowers:executing-plans: do the tasks yourself in this session, one at a time, no implementer subagents. Before the PR, run one realistic end-to-end check (see CLAUDE.md, Working lean). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the old roadmap generator with the anchored-hybrid pathway engine: a curated course catalogue, a matcher, anchored and generated builders, link verification, real books, practice links, and anonymous pathways with claiming and tracking.

**Architecture:** A committed YAML catalogue is validated by Pydantic and synced into Postgres on start. A request is matched to one course (anchored, no LLM) or outlined by the LLM (generated). Every link passes `verify_url()` with a 7-day cache. Books are confirmed against Open Library. A pathway snapshots its steps at build time. Builds run as an in-process background task and stream steps to the client over SSE. A daily in-process job re-checks old links and deletes expired anonymous pathways.

**Tech Stack:** FastAPI, SQLAlchemy async, Alembic, Postgres (JSONB), Pydantic v2, PyYAML, rapidfuzz, httpx, existing `llm_tracker` (Groq/Ollama) and `resource_search` (YouTube).

**Spec:** `docs/superpowers/specs/2026-12-06-itera-rebuild-design.md` (sections 5.1–5.3, 5.6, 5.7 data, 5.9 phase 2)

## Global Constraints

- Branch `phase2/pathway-engine` from `rebuild`; PR back into `rebuild`. Commits authored by xK3yx, no AI trailers, conventional commits.
- Anchored pathways use **no LLM** and return in **< 2 s**. Generated pathways show their first step in **< 10 s**.
- **No unverified link is ever stored as visible.** No book is shown unless Open Library confirms it.
- English-only resources (existing `resource_search` rules v3 apply).
- Matching order: exact tag → alias → fuzzy (rapidfuzz `token_set_ratio` ≥ 90) → LLM choice among the top 10 → none.
- Catalogue rules: free to audit, English, a university or established open-courseware programme, stable https URLs, clear units, 3–6 key points per unit.
- Link cache 7 days. Book cache 30 days. Anonymous unowned pathways deleted 90 days after creation.
- Public pathway id: 22 chars from `secrets.token_urlsafe(16)`.
- The app runs with no `GROQ_API_KEY`/Ollama and no `YOUTUBE_API_KEY`. Generated pathways then return a clear 503 message. Anchored pathways work normally.
- The old UI may be broken on `rebuild` during this phase (the spec allows it). No compatibility layer.

## Quality rules from the phase 1 live test

Two real roadmaps generated on 2026-12-16 by the old engine showed four problems. The new engine must not repeat them:

- **Q1 Skip what the learner already knows.** A "Backend Developer" asking for "cybersecurity engineer using Python" got Python basics, Flask, Django REST Framework, SQL and ORMs for 16 of 32 topics. Background and current role go into the outline prompt, and the anchored builder's `before_you_start` logic already covers catalogue prerequisites.
- **Q2 Stay in the stack the goal names.** The same roadmap had "Secure Coding Practices for C" and "Input Validation in C". A generated step may not teach a programming language that appears in neither the request text, the goal nor the background. Detect with the existing `resource_search.languages_in()`.
- **Q3 One link per pathway.** 157 resources, 135 unique. A URL appears at most once in a pathway (the first step keeps it). Practice links appear once, on the first step that gets them.
- **Q4 Fit the time the learner has.** "Data analyst in 6 months, 5 h/week" got 158 h (about 7.3 months). `PathwayRequest` gains `weeks?: 1–104`. When `weeks` and `hours_per_week` are both given, the budget is `weeks × hours_per_week`.
- **LLM settings:** the matcher's LLM choice runs at temperature 0. The outline call keeps the existing default but its output is checked by Q2 and Q4.

## Review Focus

1. **A request that matches two catalogue courses** (e.g. "python" → CS50P and CS50x): the lower `priority` among level-fitting courses wins, deterministically.
2. **A course unit whose URL now 404s:** the step falls back to the course's main page with `note="Unit page unavailable"`, and the pathway still builds.
3. **The LLM returns malformed JSON or 2 steps instead of 6–12:** retry once, then fail the pathway with `status="failed"` and a readable `error`. Never save a half-pathway as `ready`.
4. **Open Library is down or slow (> 5 s):** books come back empty, the pathway still completes, and the error is logged. A Book that wasn't confirmed is never shown.
5. **A client opens the SSE stream after the build has already finished:** it receives every step, then `done`, then the stream closes.

---

### Task 1: New data model and drop the old roadmap tables

**Files:**
- Create: `app/models/catalogue.py`, `app/models/pathway.py`, `app/models/link_check.py`, `app/models/book_cache.py`
- Delete: `app/models/generated_roadmap.py`, `roadmap.py`, `roadmap_enrollment.py`, `study_schedule.py`. Also `app/routers/generated_roadmaps.py`, `roadmap_progress.py`, `knowledge_base.py`, `app/services/roadmap_service.py`, `app/services/fuzzy_match.py`, and their tests.
- Modify: `app/models/__init__.py`, `app/main.py` (router list), `app/routers/admin.py` (keep only the LLM-log routes; drop anything querying deleted tables)
- Create: `alembic/versions/h4i5j6k7l8m9_pathways_v4.py`
- Test: `tests/test_models_v4.py`

All paths are relative to `itera-backend/`.

**Interfaces (Produces):**
- `Course`: `id` str PK (slug), `title`, `institution`, `url`, `cost_note`, `level` (`beginner|intermediate|advanced`), `priority` int, `next_course_id` str|None, `tags` ARRAY(str), `aliases` ARRAY(str), `prerequisites` ARRAY(str), `readings` JSONB (list of `{title, author, chapter_note?}`)
- `CourseUnit`: `id` uuid, `course_id` FK, `position` int, `title`, `url`, `hours` float, `problem_sets` JSONB (`[{name, url}]`), `key_points` JSONB (list[str])
- `CatalogueMeta`: single row, `file_hash` str, `synced_at`
- `Pathway`:
  - `id` String(22) PK, `owner_id` uuid FK users nullable, `skill` str, `request` JSONB (`{text, background?, hours_per_week?, goal?}`)
  - `kind` (`anchored|generated`), `course_id` str nullable (no FK; snapshot), `title`
  - `status` (`building|ready|failed`), `error` str nullable
  - `before_you_start` JSONB list, `next_course` JSONB nullable, `review_enabled` bool default true
  - `source_pathway_id` str nullable, `created_at`
- `PathwayStep`:
  - `id` uuid, `pathway_id` FK cascade, `position`, `title`, `goal`, `hours`, `key_points` JSONB
  - `resources` JSONB (`[{kind: lecture|reading|video|practice, title, url, source, note?}]`), `problem_sets` JSONB, `book` JSONB nullable
- `PathwayBook`: `pathway_id`, `position`, `work_key`, `title`, `authors` ARRAY, `year` int|None, `cover_id` int|None, `url`
- `LinkCheck`: `url` PK (text), `ok` bool, `status` int|None, `checked_at`
- `BookCache`: `skill_key` PK, `books` JSONB, `cached_at`
- Migration: drop `knowledge_bases`, `generated_roadmaps`, `roadmap_enrollments`, `progress_logs` (whatever the existing names are; read the earlier migrations), `study_schedules`, `roadmaps`. Keep `users`, `sessions`, `messages`, `llm_call_logs`, `resource_cache`. Create the new tables.

- [ ] **Step 1: Write failing tests** (SQLite via the existing `conftest.py` type swaps):
  - `test_pathway_with_steps_roundtrip`: create a Pathway (owner None) with 2 steps; reload; steps are ordered by `position`; `resources` JSON survives
  - `test_delete_pathway_cascades_steps`
  - `test_old_models_gone`: `"generated_roadmaps" not in Base.metadata.tables`
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** the models, migration, and removals. Add `rapidfuzz` to `pyproject.toml` (`uv add rapidfuzz`).
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: pass. Then `docker compose up` and check the logs. Expected: the migration applies on a database that has phase-1 data.
- [ ] **Step 5: Commit** `feat!: replace roadmap tables with pathway model` with body `BREAKING CHANGE: old roadmaps, knowledge bases and enrollments are dropped; users are kept.`

### Task 2: Catalogue schema, validation and sync

**Files:**
- Create: `app/catalogue/schema.py`, `app/catalogue/sync.py`, `data/catalogue/courses.yaml` (two courses as a placeholder until Task 10), `data/catalogue/practice.yaml` (placeholder), `tests/fixtures/catalogue_small.yaml`
- Modify: `app/bootstrap.py` (call sync after migrations)
- Test: `tests/test_catalogue.py`

**Interfaces:**
- `class Catalogue(BaseModel): courses: list[CourseIn]`. `CourseIn`/`UnitIn` mirror the Task 1 columns. `key_points: conlist(str, min_length=3, max_length=6)`. URLs are `HttpUrl` with an https scheme.
- `load_catalogue(path: Path) -> Catalogue`. Raises `CatalogueError` listing every problem: duplicate ids; unknown `next_course_id`/`prerequisites`; a course with 0 units; a non-https URL.
- `async sync_catalogue(db, path: Path) -> bool`. If the sha256 of the file equals `CatalogueMeta.file_hash`, return False. Otherwise replace all courses and units in one transaction, update the meta, and return True.

- [ ] **Step 1: Write failing tests**
  - `test_valid_fixture_loads`: 2 courses
  - `test_two_key_points_rejected`: the error names the course id and unit position
  - `test_unknown_next_course_rejected`
  - `test_sync_inserts_then_skips_when_unchanged`: first call True with N units in the db; second call False
  - `test_sync_replaces_on_change`
- [ ] **Step 2: Run, expect FAIL.** **Step 3: Implement.** **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat: course catalogue schema and startup sync`

### Task 3: Link verification

**Files:**
- Create: `app/pathways/verify.py`
- Test: `tests/test_verify.py` (use `httpx.MockTransport`)

**Interfaces:**
- `SOFT_404: list[tuple[str, str]]`: (host substring, body substring) pairs, starting with `("youtube.com", "Video unavailable")` and `("youtube.com", "This video isn't available")`.
- `async verify_url(url: str, client: httpx.AsyncClient, db, *, max_age: timedelta = timedelta(days=7)) -> bool`:
  - a cached `LinkCheck` younger than `max_age` is returned without a request
  - otherwise HEAD, falling back to GET on 405/403/501, `follow_redirects=True`, timeout 5 s
  - ok = final 2xx and no soft-404 match (the body is only fetched for hosts listed in `SOFT_404`)
  - upsert the `LinkCheck`
- `async verify_many(urls, client, db, concurrency=8) -> dict[str, bool]`

- [ ] **Step 1: Write failing tests**
  - 200 → True
  - 404 → False
  - HEAD 405 then GET 200 → True
  - YouTube 200 with "Video unavailable" → False
  - a fresh cached True is returned without hitting the transport (the transport raises if called)
  - a stale cached entry gets re-checked
  - a timeout → False and stored
- [ ] **Step 2: Run, expect FAIL.** **Step 3: Implement.** **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `feat: cached link verification with soft-404 detection`

### Task 4: Matcher

**Files:**
- Create: `app/pathways/matcher.py`
- Test: `tests/test_matcher.py`

**Interfaces:**
- `normalise_skill(text: str) -> str`: lowercase; strip leading phrases such as "learn", "i want to learn", "how to", "become good at"; collapse whitespace; strip punctuation.
- `@dataclass MatchResult: course_id: str | None; method: Literal["exact","alias","fuzzy","llm","none"]`
- `async match_course(skill: str, background: str | None, courses: list[Course], llm_choose: Callable[[str, list[Course]], Awaitable[str | None]] | None) -> MatchResult`
  - Candidates per stage are filtered by level fit:
    - beginner courses always fit
    - intermediate/advanced fit only if all their `prerequisites` course titles or tags appear (fuzzy ≥ 85) in `background`
    - when nothing fits, fall back to the unfiltered candidates
  - Within a stage the winner is the lowest `priority`, then `id` ascending.
  - The LLM stage receives the top 10 by fuzzy score. It's skipped when `llm_choose` is None.
- `async llm_choose_course(skill, candidates) -> str | None`: uses `tracked_llm_call_with_json_retry` with `call_type="match_course"`. Returns an id from the candidates or None. An invalid id → None.

- [ ] **Step 1: Write failing tests** (fixture courses; no real LLM)
  - "Learn Python" → `cs50p` via exact
  - an alias "py" → alias
  - "pyhton programming" → fuzzy
  - "python" matching both cs50p (priority 1) and cs50x (priority 2) → cs50p
  - an intermediate course with an unmet prerequisite loses to a beginner course
  - "knitting" with a fake `llm_choose` returning None → `none`
  - an LLM returning an unknown id → `none`
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: catalogue matcher with level-aware tie-breaking`

### Task 5: Practice map and books

**Files:**
- Create: `app/pathways/practice.py`, `app/pathways/books.py`
- Test: `tests/test_practice.py`, `tests/test_books.py`

**Interfaces:**
- `practice.yaml` shape: `platforms: [{id, name, url, tags: [..]}]`. `practice_for(tags: list[str], platforms) -> list[dict]` returns up to 2 `{kind:"practice", title, url, source}`, ranked by tag overlap and then file order.
- `async find_books(skill: str, readings: list[dict], client, db, llm_propose: Callable | None) -> list[dict]`:
  1. return `BookCache` if younger than 30 days
  2. candidates = readings + (`llm_propose(skill)` → up to 6 `{title, author}`) when available
  3. for each: `GET https://openlibrary.org/search.json?title=..&author=..&limit=5&fields=key,title,author_name,first_publish_year,cover_i` (timeout 5 s); accept the first doc with title `token_set_ratio` ≥ 90 and an author match ≥ 85
  4. dedupe by work key, keeping catalogue readings first
  5. cap at 4
  6. cache
  - Book dict: `{work_key, title, authors, year, cover_id, url: "https://openlibrary.org"+key, chapter_note?}`
- `async llm_propose_books(skill) -> list[dict]` (`call_type="propose_books"`).

- [ ] **Step 1: Write failing tests** (MockTransport for Open Library)
  - a confirmed book → returned with a url
  - an unconfirmed title (no doc ≥ 90) → dropped
  - Open Library timing out → `[]` with no exception
  - readings come before LLM proposals
  - the cache is hit on the second call (the transport raises)
  - practice: Python tags → Exercism first
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: Open Library-confirmed books and practice map`

### Task 5b: Formal routes

**Files:**
- Create: `app/pathways/formal_routes.py`, `data/catalogue/formal_routes.yaml` (two entries as a placeholder until Task 10)
- Test: `tests/test_formal_routes.py`

**Interfaces:**
- Pydantic `FormalRoute{id, tags, aliases, gated: bool, summary, ladder: list[{step, detail?}], naming_notes: list[str], licence_note: str|None, sources: list[{title, url}]}`, plus `load_formal_routes(path) -> list[FormalRoute]`. It rejects duplicate ids and non-https sources.
- `match_formal_route(skill: str, routes) -> FormalRoute | None`: `normalise_skill`, then exact tag → alias → `token_set_ratio` ≥ 90. No LLM.
- The pathway gets `formal_route` (JSONB, nullable) and `formal_route_collapsed: bool` (= `not route.gated`). Add a migration column on `pathways`. Both builders (Tasks 6 and 7) set it, and `GET /api/pathways/{id}` returns it.
- Every `sources` URL passes `verify_url()` at catalogue check time (Task 10's CLI).

- [ ] **Step 1: Write failing tests**
  - "I want to learn law" → the law route, `gated` true
  - "criminal justice" → matches the law or criminal-justice entry by alias
  - "python" → None
  - a non-gated match → `formal_route_collapsed` true
  - a duplicate id → load error
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: formal routes for degree- and licence-gated skills`

### Task 6: Anchored builder

**Files:**
- Create: `app/pathways/drafts.py`, `app/pathways/anchored.py`
- Test: `tests/test_anchored.py`

**Interfaces:**
- `drafts.py`: dataclasses `StepDraft(title, goal, hours, key_points, resources, problem_sets, book)` and `PathwayDraft(kind, title, course_id, steps, books, before_you_start, next_course)`.
- `async build_anchored(course: Course, units: list[CourseUnit], background: str | None, all_courses: dict[str, Course], client, db) -> PathwayDraft`:
  - one step per unit, in order; `goal` = the unit's first key point
  - resources = `[{kind:"lecture", title: unit.title, url: unit.url, source: course.institution}]` + `practice_for(course.tags)` on each step
  - verify every URL (`verify_many`):
    - a dead lecture → replaced with `course.url` plus `note:"Unit page unavailable"`
    - a dead problem set or practice link → dropped
  - `before_you_start` = prerequisites whose title/tags aren't in background → `[{course_id, title, url}]`
  - `next_course` from `next_course_id`
  - books via `find_books(skill=course.title, readings=course.readings, llm_propose=None)`; the first book with a `chapter_note` becomes `step.book` for the matching unit when the note names a unit position (`unit: n` field in the readings)

- [ ] **Step 1: Write failing tests**
  - a 3-unit fixture → 3 steps in order with key points copied
  - a dead unit URL → fallback with the note
  - a dead problem set dropped
  - an unmet prerequisite → `before_you_start` has 1 entry
  - a met prerequisite (background "I finished CS50x") → empty
  - `next_course` filled
  - no LLM function is called (pass sentinels that raise)
  - built in < 2 s with a mocked transport (`time.perf_counter`)
  - **Q3:** a URL shared by two units appears once; practice links appear on the first step only
  - **Q4:** a course totalling 120 h with `weeks=10, hours_per_week=5` → `budget_note` as in Task 7 (units are never cut from a catalogue course)
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: anchored pathway builder`

### Task 7: Generated builder

**Files:**
- Create: `app/pathways/generated.py`
- Test: `tests/test_generated.py`

**Interfaces:**
- `async outline(skill: str, request: dict) -> list[dict]`. One `tracked_llm_call_with_json_retry(call_type="pathway_outline", max_retries=1)`. Returns `{"title": str, "steps": [{title, goal, hours, key_points: [3-6], reading_links: [{title, url}] (≤2)}]}` with 6–12 steps. Anything else raises `OutlineError`.
- `async fill_step(step: dict, skill: str, courses: list[Course], units_by_course, client, db, yt_key: str | None) -> StepDraft`:
  - if `normalise_skill(step.title)` fuzzy-matches (≥ 90) a catalogue unit title for a course sharing a tag with the skill, use that unit's lecture + problem sets
  - verified `reading_links` → `kind:"reading"`
  - one YouTube video via `resource_search.find_youtube` when `yt_key` is set (catch quota/HTTP errors → none)
  - practice via `practice_for`
  - no verified resource at all → `resources=[]` (the frontend shows the "no checked resource" note)
- `async build_generated(skill, request, ..., on_step: Callable[[int, StepDraft], Awaitable[None]]) -> PathwayDraft`: outline, then fill steps concurrently (semaphore 3), calling `on_step` in position order as soon as each consecutive step is ready; then books via `find_books(llm_propose=llm_propose_books)`.

- [ ] **Step 1: Write failing tests** (fake LLM functions injected via monkeypatch)
  - a valid outline → steps in order
  - a 2-step outline → `OutlineError` after 1 retry
  - a dead reading link dropped
  - a YouTube error → step still built
  - `on_step` called in position order even when step 2 finishes before step 1
  - a step matching a catalogue unit uses that unit's lecture
  - **Q1:** the outline prompt contains the request's `background` and `goal` text, and the instruction to leave out what the background already covers (assert on the messages passed to the fake LLM)
  - **Q2:** an outline whose step titles name a language not in the request, goal or background (fake LLM returns "Input Validation in C" for a Python request) is retried once with that complaint; if it still drifts, the drifting steps are dropped, and if fewer than 6 remain → `OutlineError`
  - **Q2 negative:** "C++ game engines" keeps a step titled "Memory management in C++"
  - **Q3:** two steps whose resources share a URL → the second step loses it; a practice link appears on one step only
  - **Q4:** with `weeks=26, hours_per_week=5` (budget 130), an outline totalling 158 h is retried once with the budget stated; if still over by more than 10 %, the pathway keeps it and gets `budget_note` = "This plan needs about N weeks at your pace, M more than you asked for." Within 10 % → no note
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: generated pathway builder with verified resources`

### Task 8: Pathway service, API, SSE, claim and track

**Files:**
- Create: `app/pathways/service.py`, `app/pathways/stream.py`, `app/routers/pathways.py`, `app/schemas/pathways.py`
- Modify: `app/main.py`, `app/middleware/auth_middleware.py` (add `get_optional_user`)
- Test: `tests/test_pathways_api.py`

**Interfaces:**
- `stream.py`: `class BuildBroadcaster` with `subscribe(pid) -> asyncio.Queue`, `publish(pid, event: dict)`, `close(pid)`. Module singleton `broadcaster`.
- `service.py`:
  - `async create_pathway(db, request: PathwayRequest, owner_id: UUID | None) -> Pathway`: inserts `status="building"`, schedules `_build(pid)` with `asyncio.create_task` (strong ref kept), returns at once. If there's no catalogue match and no LLM is configured, raise `NoGeneratorError` before inserting.
  - `_build`: match → anchored or generated. Each step is persisted, then published as `{"type":"step","step":{...}}`. Then books are persisted. `status="ready"` → publish `{"type":"done"}`. On any exception: delete the steps, `status="failed"`, `error`=a readable message, publish `{"type":"failed","error":...}`.
- Routes (prefix `/api/pathways`):
  - `POST /` (optional auth): body `PathwayRequest{text: str (2–200 chars), background?: ≤500, hours_per_week?: 1–60, weeks?: 1–104, goal?: ≤200}` → 201 `{id, status}`. `NoGeneratorError` → 503 `{"detail": "\"<skill>\" isn't in the course catalogue yet, and AI pathways need GROQ_API_KEY or a local Ollama. Add one to .env and restart."}`
  - `GET /{id}` (public) → the pathway with steps, books, and `owned_by_me` bool
  - `GET /{id}/stream` (public, `text/event-stream`): send `step` events for the steps already saved, then live events until `done`/`failed`; if the pathway is already terminal, send its steps and the terminal event, then close. Heartbeat comment every 15 s.
  - `POST /claim` (auth) body `{ids: list[str] ≤ 50}` → sets `owner_id` on those with `owner_id IS NULL`; returns `{claimed: [...]}`
  - `POST /{id}/track` (auth) → a copy (new id, `source_pathway_id`, steps and books duplicated, owner = user); returns `{id}`. If the user already owns `id` → 409
  - `GET /` (auth) → the user's pathways `[{id, title, kind, status, created_at, step_count}]`
  - `DELETE /{id}` (auth, owner only) → 204

- [ ] **Step 1: Write failing tests** (anchored path with the fixture catalogue; generated path with a monkeypatched fake LLM)
  - POST anonymous → 201, then GET until `ready` (poll ≤ 2 s) has the steps
  - a stream opened after ready yields N `step` events then `done`
  - a stream during a build (the fake builder awaits an event the test releases) yields live steps in order
  - no LLM + an unknown skill → 503 with the message text
  - claim sets the owner; claiming an owned pathway is ignored
  - track creates an independent copy (deleting the original keeps the copy)
  - DELETE by a non-owner → 404
  - a failed build leaves no steps and `status="failed"`
  - `GET /{id}` returns `budget_note` (null when within budget or no `weeks` given)
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: pathway API with streaming builds, claiming and tracking`

### Task 9: Daily maintenance job

**Files:**
- Create: `app/jobs.py`
- Modify: `app/main.py` (lifespan starts the job unless `settings.run_jobs` is False; tests set it False)
- Modify: `app/config.py` (`run_jobs: bool = True`)
- Test: `tests/test_jobs.py`

**Interfaces:**
- `async sweep_links(db, client) -> int`: re-verify each URL referenced by a `ready` pathway or catalogue unit whose `LinkCheck` is older than 7 days. For a pathway step whose link is now dead, apply the same fallback/drop rule as Task 6. Returns the number re-checked.
- `async expire_anonymous(db, now) -> int`: delete pathways with `owner_id IS NULL` and `created_at < now - 90 days`.
- `async daily_loop()`: run both, then sleep 24 h; log and swallow errors.

- [ ] **Step 1: Write failing tests**
  - a pathway 91 days old and unowned is deleted; an 89-day-old one or an owned one is kept
  - a stale dead video link is removed from its step; a dead lecture link is replaced by the course URL
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: daily link sweep and anonymous pathway expiry`

### Task 10: Draft the initial catalogue and practice map. **Owner STOP**

**Files:**
- Modify: `data/catalogue/courses.yaml`, `data/catalogue/practice.yaml`
- Create: `docs/catalogue-review.md` (a readable table for the owner)

Proposed courses (about 12). Verify each is still free, in English, and has stable unit pages, and swap any that fail the rules:

| Course | Field |
|---|---|
| CS50x (Harvard) | CS |
| CS50P (Harvard) | Python |
| CS50W (Harvard) | web |
| CS50 AI (Harvard) | AI |
| MIT 18.01SC Single Variable Calculus | maths |
| MIT 18.06SC Linear Algebra | maths |
| Harvard Stat 110 Probability | data |
| Open Yale MUSI 112 Listening to Music | music |
| MIT 21G.101 or 21G.701 (introductory Chinese or Spanish) | language |
| Open Yale ECON 252 Financial Markets | finance |
| MIT 15.516 Financial and Managerial Accounting | business |
| An MIT OCW writing course (e.g. 21W.755) | writing |
| Open Yale PHYS 200 Fundamentals of Physics | science |

Practice platforms must be free to use (at least a free tier with real exercises). Candidates: Exercism, Project Euler, Kaggle Learn, Khan Academy, musictheory.net, Codewars, Frontend Mentor.

- [ ] **Step 1:** For each course, from its own pages: units with URLs, hours estimate, problem sets with URLs, 3–6 key points per unit written from the unit's stated content, `readings` from the syllabus, tags/aliases, level, priority, prerequisites, next.
- [ ] **Step 2:** Run `uv run python -m app.catalogue.check data/catalogue/courses.yaml`. (Add this small CLI: it validates and runs `verify_many` on every URL, then prints the dead ones.) Expected: 0 schema errors, 0 dead links.
- [ ] **Step 2b:** Draft `data/catalogue/formal_routes.yaml` with about 20 entries: law, criminal justice, medicine, nursing, pharmacy, dentistry, physiotherapy, veterinary medicine, psychology/counselling, social work, teaching, accounting, architecture, civil/electrical/mechanical engineering, electrician, plumbing, welding, carpentry, and computer science (non-gated).
  - Use O*NET OnLine's education, CIP and apprenticeship sections for the matching occupations, plus official public pages.
  - Degree levels and fields only, never universities or programmes.
  - Each entry gets `naming_notes` for known international differences.
  - Run the catalogue check CLI over its `sources` (0 dead).
- [ ] **Step 3:** Write `docs/catalogue-review.md` with one row per course (institution, units, problem sets count, why chosen) plus the practice map, plus a table of the formal routes (skill → gated? → ladder → naming notes).
- [ ] **Step 4: Commit** `feat: initial course catalogue and practice map`
- [ ] **STOP: owner reviews `docs/catalogue-review.md` and approves or requests changes before Task 11.**

### Task 11: Pathway eval, benchmarks and PR. **Owner STOP**

**Files:**
- Create: `scripts/eval_pathways.py`, `docs/pathway-eval.md` (generated)
- Modify: `itera-backend/scripts/bench.py` (add pathway timings)

- [ ] **Step 1:** `eval_pathways.py` runs 15 requests across fields against the running stack and writes a markdown report. The requests:
  - Python
  - "web development"
  - "machine learning, I know Python"
  - calculus
  - "linear algebra"
  - "music theory for guitar"
  - "Spanish"
  - bookkeeping
  - "investing basics"
  - "creative writing"
  - "physics"
  - watercolour painting
  - "public speaking"
  - "chess openings"
  - "3D animation in Blender"
  - **R1 (Q1, Q2, Q3):** text "cybersecurity engineer using Python", background "I work as a backend developer (Python, Django, SQL)", 12 h/week
  - **R2 (Q4):** text "data analyst", background "career switcher, no programming yet", 5 h/week, weeks 26
  
  For each request the report lists: kind, course, step titles, resource count per step, dead links (must be 0), books (title + author), practice, and time to the first step and to done.
- [ ] **Step 2:** Run the eval with the owner's Groq key and the YouTube key. Expected:
  - every catalogue-covered request is `anchored` in < 2 s
  - every other request is `generated`, with its first step in < 10 s
  - 0 dead links; 0 unconfirmed books
  - **R1:** no step teaches Python basics, Django, Flask or SQL; no step names a language other than Python; no URL repeats
  - **R2:** total hours ≤ 143 (130 + 10 %), or a `budget_note` is shown
  - The report shows R1 and R2 first, with a pass/fail line for each rule
- [ ] **Step 3:** Add the pathway timings to `bench.py` and record them.
- [ ] **Step 4: Commit** `test: pathway eval across fields`
- [ ] **STOP: owner reads `docs/pathway-eval.md` and says go/no-go.** On go: open a PR `phase2/pathway-engine` → `rebuild` titled `feat: anchored-hybrid pathway engine`, with the eval summary and the bench numbers.
