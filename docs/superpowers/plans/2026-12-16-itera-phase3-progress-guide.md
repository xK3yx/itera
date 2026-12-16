# Itera Phase 3: Progress and Guide Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use anthropic-skills:lean-plan-execution with superpowers:executing-plans: do the tasks yourself in this session, one at a time, no implementer subagents. Before the PR, run one realistic end-to-end check (see CLAUDE.md, Working lean). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Recall-based progress on pathway steps (explain, flip, self-check), optional grounded AI feedback, a Leitner review box, a dated journal, a problem-set checklist, and the optional guide chatbot with verified suggestions. Backend and API only; the screens come in phase 4.

**Architecture:** Two new tables hold progress: `recall_entries` (the journal) and `review_cards` (one Leitner card per user and step). Leitner rules live in a pure module. AI feedback is one JSON call grounded in the step's key points. The guide reuses the old `sessions`/`messages` tables (adapted to belong to a pathway), streams its answer over SSE, and checks every suggested link and book before they are shown.

**Tech Stack:** FastAPI, SQLAlchemy async, Alembic, Postgres (JSONB), Pydantic v2, httpx, the existing `llm_tracker` (Groq/Ollama), `pathways.verify.verify_many`, `pathways.books._confirm`.

**Spec:** `docs/superpowers/specs/2026-12-06-itera-rebuild-design.md` (sections 2, 5.4, 5.5, 5.6, 5.9 phase 3)

## Sessions

Run this plan in three Claude Code sessions to stay clear of context compaction:

- **A:** Tasks 1–4 (data model, Leitner rules, recall API, AI feedback). Stop, push, update `docs/superpowers/plans/phase3-progress.md`.
- **B:** Tasks 5–8 (journal, review, checklist, guide).
- **C:** Task 9 (realistic end-to-end run, whole-branch review, PR). Owner STOP before the PR.

## Global Constraints

- Branch `phase3/progress-guide` from `rebuild`; PR back into `rebuild`. Commits authored by xK3yx, no AI trailers, conventional commits.
- Recall, journal, review, the checklist (server side) and the guide need an account **and ownership of the pathway** (`pathway.owner_id == user.id`). Anonymous viewers keep reading pathways as in phase 2; any progress route returns 401 without a token and 404 for a pathway the user doesn't own (don't reveal it exists).
- Self-check needs no AI and must work with no `GROQ_API_KEY` and no Ollama.
- Leitner intervals: box 1 = 1 day, box 2 = 3 days, box 3 = 7 days, box 4 = 30 days. *Got it* moves right one box, *Partly* stays, *Missed* goes to box 1. *Got it* in box 4 = **learned**: out of review, still in the journal and on the pathway with its date.
- Spaced review is on by default per pathway (`pathways.review_enabled`, already in the model). Off = recall still writes the journal; no card is scheduled.
- AI feedback: one LLM call, grounded in the key points only, **temperature 0**, `max_tokens` ≥ 1500 (reasoning models), target < 6 s.
- The guide: hidden when no LLM is configured. Context = background, step states, recent self-check results. Journal text only when the learner ticks "include my notes". Every suggested link passes `verify_many`; every suggested book passes Open Library confirmation; anything unconfirmed is shown as plain text marked "not verified", never as a link.
- Nothing ever disappears from the journal. Deleting a pathway deletes its progress (cascade); that is the only delete.
- Ticking a problem set never counts as recall.

## Review Focus

1. **Two recalls of the same step on the same day:** both are saved as journal entries; the card moves once per recall (no "already reviewed today" lock), and `due_at` is computed from the latest recall. Test in Task 3.
2. **Pathway re-tracked by its owner after recalls** (`POST /track` makes a copy): the copy starts with no progress; the original keeps its entries. Test in Task 3.
3. **AI feedback returns key-point indexes out of range, duplicates, or text instead of JSON:** out-of-range and duplicate indexes are dropped, one retry on bad JSON, then a readable 502 and the entry stays saved without feedback. Test in Task 4.
4. **Review switched off with cards already due:** they stop appearing in `/api/review/due`; switching it back on brings them back with their old box and due dates. Test in Task 6.
5. **The guide's model invents a link or book mid-answer:** the streamed text never shows an unverified URL as a link; the final event marks it "not verified". Test in Task 8.

---

### Task 1: Progress data model

**Files:**
- Create: `itera-backend/app/models/progress.py`, `itera-backend/alembic/versions/<rev>_progress_v1.py`
- Modify: `itera-backend/app/models/__init__.py`, `itera-backend/app/models/session.py` (add `pathway_id`)
- Test: `itera-backend/tests/test_progress_models.py`

**Interfaces:**
- `RecallEntry`: `id` uuid PK; `user_id` uuid FK users (cascade); `pathway_id` str(22) FK pathways (cascade), indexed; `step_id` uuid FK pathway_steps (cascade); `step_position` int; `step_title` str (copied, so the journal reads well even if titles change); `text` Text (1–4000 chars); `built` Text nullable (≤ 1000); `mark` str in `got|partly|missed`; `feedback` JSONB nullable `{covered: [int], missed: [int], advice: str}`; `created_at` tz.
- `ReviewCard`: PK (`user_id`, `step_id`); `pathway_id` (cascade, indexed); `box` int 1–4; `due_at` tz nullable; `learned_at` tz nullable; `last_mark` str; `updated_at`.
- `StepCheck`: PK (`user_id`, `step_id`); `pathway_id` (cascade); `done` JSONB list[int] (problem-set indexes).
- `Session.pathway_id` str(22) FK pathways (cascade), nullable, indexed. `Session.user_id` gets `ondelete="CASCADE"`.

- [ ] **Step 1: Write failing tests:** the migration upgrades from the current head and downgrades cleanly; deleting a pathway removes its entries, cards, checks and guide sessions; deleting a user removes theirs; a `RecallEntry` with `mark="maybe"` is rejected by a CHECK constraint.
- [ ] **Step 2–4:** FAIL → implement → PASS (full suite too).
- [ ] **Step 5: Commit** `feat: progress tables for recall, review and checklists`

### Task 2: Leitner rules

**Files:**
- Create: `itera-backend/app/progress/__init__.py`, `itera-backend/app/progress/leitner.py`
- Test: `itera-backend/tests/test_leitner.py`

**Interfaces:**
- `INTERVALS = {1: timedelta(days=1), 2: timedelta(days=3), 3: timedelta(days=7), 4: timedelta(days=30)}`
- `@dataclass(frozen=True) CardState(box: int, due_at: datetime | None, learned_at: datetime | None)`
- `def first_recall(mark: str, now: datetime) -> CardState` — the card enters box 1, then the mark is applied once (so a first *Got it* lands in box 2, due in 3 days).
- `def apply_mark(state: CardState, mark: str, now: datetime) -> CardState`
- `def step_state(has_entries: bool, learned: bool, is_current: bool) -> str` → `not_started | current | recalled | learned`

- [ ] **Step 1: Write failing tests:**
  - first recall *Missed* → box 1, due now + 1 day; *Partly* → box 1, + 1 day; *Got it* → box 2, + 3 days
  - box 2 *Got it* → box 3, + 7 days; box 3 *Got it* → box 4, + 30 days; box 4 *Got it* → `learned_at=now`, `due_at=None`, box stays 4
  - box 3 *Partly* → box 3, due + 7 days from now; box 3 *Missed* → box 1, + 1 day
  - a learned card given *Missed* (recalled again later) → box 1, `learned_at` cleared, due + 1 day
  - an unknown mark → `ValueError`
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: Leitner review rules`

### Task 3: Recall API

**Files:**
- Create: `itera-backend/app/progress/service.py`, `itera-backend/app/routers/progress.py`, `itera-backend/app/schemas/progress.py`
- Modify: `itera-backend/app/main.py`, `itera-backend/app/routers/pathways.py` (`GET /{pid}` adds `progress` when the caller owns it)
- Test: `itera-backend/tests/test_recall_api.py`

**Interfaces:**
- `async def owned_pathway(db, pid: str, user) -> Pathway` — raises 404 unless `owner_id == user.id`.
- `async def record_recall(db, pathway, step, user, text: str, built: str | None, mark: str, now: datetime) -> tuple[RecallEntry, ReviewCard | None]` — saves the entry; updates or creates the card only when `pathway.review_enabled`.
- `async def step_states(db, pathway, user) -> dict[str, dict]` keyed by step id: `{state, entries: int, last_mark, box, due_at, learned_at, checks: [int]}`. *Current* = the lowest-position step with no entries.
- Routes (prefix `/api/progress`, auth):
  - `POST /pathways/{pid}/steps/{step_id}/recall` body `{text: 1–4000, built?: ≤1000, mark: "got"|"partly"|"missed"}` → 201 `{entry: {...}, card: {...} | null, step_state}`
  - `GET /pathways/{pid}` → `{steps: step_states, review_enabled}`
  - Phase 2's `GET /api/pathways/{pid}` gains `progress`: the same object for the owner, `null` for anyone else.

- [ ] **Step 1: Write failing tests:**
  - owner recalls step 1 with *Got it* → 201, card box 2, due + 3 days, step state `recalled`, step 2 becomes `current`
  - no token → 401; another user → 404; anonymous pathway (no owner) → 404
  - text of 0 or 4001 chars → 422; mark "maybe" → 422
  - review off → entry saved, `card` is null, no card row
  - **Review Focus 1:** two recalls the same day → 2 entries; card moved twice; `due_at` from the latest
  - **Review Focus 2:** `track` after recalls → the copy's `progress` shows every step `not_started`/`current`; the original unchanged
  - works with no LLM configured
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: recall and step progress API`

### Task 4: AI feedback

**Files:**
- Create: `itera-backend/app/progress/feedback.py`
- Modify: `itera-backend/app/routers/progress.py`
- Test: `itera-backend/tests/test_feedback.py`

**Interfaces:**
- `async def grade(key_points: list[str], text: str, built: str | None) -> dict` → `{covered: [int], missed: [int], advice: str}`. One `tracked_llm_call_with_json_retry(call_type="recall_feedback", temperature=0, max_tokens=1500, max_retries=1)`. The prompt numbers the key points from 0 and says to judge only against them. After parsing: keep ints within range, drop duplicates, any index in neither list goes to `missed`, `advice` trimmed to ≤ 300 chars.
- Route: `POST /api/progress/entries/{entry_id}/feedback` (auth, entry owner) → 200 `{feedback}`; saved on the entry. No LLM configured → 503 `{"detail": "AI feedback needs a Groq key or a local Ollama. Your self-check is saved."}`. A second request for the same entry returns the saved feedback without a new call.

- [ ] **Step 1: Write failing tests** (fake LLM via monkeypatch):
  - valid JSON → stored; indexes as given
  - **Review Focus 3:** indexes `[0, 0, 7]` with 4 key points → covered `[0]`, the rest missed; plain text twice → 502 with a readable message, entry still saved without feedback
  - temperature 0 and `max_tokens >= 1500` are passed (assert on the fake's arguments)
  - no LLM → 503 with the message above; other user's entry → 404
  - second call returns the stored feedback; the fake is called once
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: grounded AI feedback on recalls`
- [ ] **Session A ends here:** push, write `phase3-progress.md` (tasks done, commits, deviations), report.

### Task 5: Journal

**Files:**
- Modify: `itera-backend/app/progress/service.py`, `itera-backend/app/routers/progress.py`
- Test: `itera-backend/tests/test_journal.py`

**Interfaces:**
- `GET /api/progress/journal?pathway=<pid>&before=<iso>&limit=<1–100, default 50>` (auth) → `{months: [{month: "2026-12", entries: [{id, created_at, pathway_id, pathway_title, step_position, step_title, text, built, mark, feedback}]}], next_before: iso | null}`. Newest first, across all the user's pathways, or one pathway when filtered.

- [ ] **Step 1: Write failing tests:** entries from two pathways interleave newest first; grouped by month with the right month keys; the `pathway` filter; paging with `before` returns the next page with no overlap and `next_before=null` at the end; another user's entries never appear.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: journal across pathways`

### Task 6: Review session API and the review switch

**Files:**
- Modify: `itera-backend/app/progress/service.py`, `itera-backend/app/routers/progress.py`
- Test: `itera-backend/tests/test_review.py`

**Interfaces:**
- `GET /api/progress/review/due?limit=<1–50, default 20>` (auth) → `{due: [{pathway_id, pathway_title, step_id, step_title, key_points, box, due_at}], next_due_at: iso | null}`. Cards with `due_at <= now`, not learned, in pathways with review on, oldest due first. A review answer is an ordinary recall (Task 3's route), so there is no separate "answer" route.
- `PATCH /api/progress/pathways/{pid}` body `{review_enabled: bool}` (owner) → 200.

- [ ] **Step 1: Write failing tests:** only due cards are listed (freeze `now`); learned cards never; `next_due_at` when nothing is due; **Review Focus 4:** turning review off hides due cards, turning it on brings them back unchanged; a recall answering a due card moves it.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: review box API`

### Task 7: Problem-set checklist

**Files:**
- Modify: `itera-backend/app/progress/service.py`, `itera-backend/app/routers/progress.py`
- Test: `itera-backend/tests/test_checks.py`

**Interfaces:**
- `PUT /api/progress/pathways/{pid}/steps/{step_id}/checks` body `{done: list[int]}` (owner) → 200 `{done}`. Indexes outside the step's `problem_sets` → 422. Sorted, de-duplicated. Shown in `step_states[...]["checks"]`.
- `POST /api/progress/pathways/{pid}/checks/import` body `{steps: {step_id: [int]}}` (owner) → merges ticks from the browser's localStorage after sign-up (union, never removes).

- [ ] **Step 1: Write failing tests:** set and read back; out of range → 422; ticking every problem set leaves the step `current`/`not_started` (never `recalled`); import merges without removing.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: problem-set checklist`

### Task 8: The guide

**Files:**
- Create: `itera-backend/app/guide/__init__.py`, `itera-backend/app/guide/context.py`, `itera-backend/app/guide/suggest.py`, `itera-backend/app/routers/guide.py`
- Modify: `itera-backend/app/services/llm_tracker.py` (streaming), `itera-backend/app/main.py`
- Test: `itera-backend/tests/test_guide.py`

**Interfaces:**
- `llm_tracker.tracked_llm_stream(messages, call_type: str, temperature: float = 0.3, max_tokens: int = 1500) -> AsyncIterator[str]` — the same provider order as `tracked_llm_call`, `stream=True` on the OpenAI-compatible clients, one `llm_call_logs` row written when the stream ends (latency, model, provider, tokens if reported).
- `context.build(pathway, states: dict, recent: list[RecallEntry], include_notes: bool) -> str` — background (from `pathway.request`), the step list with states, a summary of the last 20 self-checks ("Missed: Loops twice; Partly: Functions"), and journal text only when `include_notes`.
- `suggest.extract(text: str) -> tuple[str, list[str], list[dict]]` — returns the reply without its trailing ```` ```books ```` JSON block, the URLs found in the reply, and the books from that block (`[{title, author}]`, at most 3). The system prompt asks the model to list any recommended books only in that block.
- `async suggest.check(urls, books, client, db) -> dict` → `{links: [{url, verified: bool}], books: [{title, author, verified: bool, url?}]}` via `verify_many` and `books._confirm` (a lookup error counts as not verified).
- Routes (prefix `/api/guide`):
  - `GET /available` (public) → `{available: bool}` from `llm_available()`.
  - `POST /pathways/{pid}` (owner) body `{message: 1–2000, include_notes: bool = false}` → `text/event-stream`: `{"type":"token","text":...}` events, then `{"type":"done","message_id":..., "links": [...], "books": [...]}`. Saves the user message and the assistant reply (without the books block) in the pathway's session (created on first use). No LLM → 503 before streaming.
  - `GET /pathways/{pid}` (owner) → the conversation `[{role, content, created_at, links?, books?}]`.
- Display contract for phase 4: tokens are shown as plain text while streaming; a URL becomes a link only after the `done` event marks it verified; unverified ones show as text with "not verified".

- [ ] **Step 1: Write failing tests** (fake stream via monkeypatch):
  - tokens arrive in order, then `done`; both messages saved in one session per pathway
  - `include_notes=false` → no journal text in the prompt (assert on the fake's messages); `true` → it's there
  - context names a step missed twice
  - **Review Focus 5:** a reply with one live URL and one dead URL → `links` marks them `true`/`false`; a books block with one real and one invented book → `true`/`false`; the books block never appears in the saved reply
  - Open Library raising → books marked not verified, the stream still ends with `done`
  - no LLM → 503; `GET /available` false; another user → 404
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: guide with verified suggestions`
- [ ] **Session B ends here:** push, update `phase3-progress.md`, report.

### Task 9: Realistic end-to-end run, review and PR. **Owner STOP**

**Files:**
- Create: `itera-backend/scripts/e2e_progress.py`
- Modify: `itera-backend/scripts/bench.py` (feedback and guide timings)

- [ ] **Step 1:** `e2e_progress.py` against the running stack with the owner's keys: sign up a throwaway user; create "Python" (anchored, CS50P) and R2 ("data analyst", background "career switcher, no programming yet", 5 h/week, 26 weeks); claim both; on CS50P step 1 recall *Got it* with a short honest explanation, then ask for feedback; on step 2 recall *Missed* with a wrong explanation, ask for feedback; tick 2 problem sets; read the journal and the due list (with a clock override for "due"); ask the guide "I keep missing step 2, what should I read?" with notes off, then on. The report prints what a learner would see: feedback for each entry (covered/missed/advice), journal months, due cards, the guide's reply with each link and book marked verified or not, and timings.
- [ ] **Step 2: Gate** (outcomes, not invented numbers): feedback on the honest explanation covers at least one key point and on the wrong one misses most of them; feedback under 6 s at the median of 3 calls; the guide shows no unverified link as a link; with no keys, recall, journal and review still work and the guide reports unavailable. If a gate fails, one fix round, then stop with a before/after table.
- [ ] **Step 3:** Whole-branch review (one Sonnet reviewer), one fix round at most.
- [ ] **Step 4: Commit** `test: progress and guide end-to-end`
- [ ] **STOP: owner reads the report and says go/no-go.** On go: PR `phase3/progress-guide` → `rebuild` titled `feat: recall, review box, journal and guide`, with the e2e summary and bench numbers.

## Out of scope for phase 3

- All screens (phase 4): the card flip, the review box, the journal view, the guide panel, print view.
- Rate limiting pathway creation and the guide (before public hosting, tracked for phase 4).
