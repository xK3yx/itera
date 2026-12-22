# Itera rebuild: design

Date: 2026-12-06 · Status: draft for owner approval · Product brief: `PRODUCT.md` · Mockups: `docs/design/itera-mockups/` (chosen board: `Cards.dc.html`)

## 1. Intent and why

Itera began as an internship project that generated tech-career roadmaps. Three problems prompted this rebuild:

1. **It doesn't run reliably on someone else's PC.** A friend hit an error on a fresh Windows machine. We couldn't get the error, so the setup has to be robust against the likely causes we found: port 80 clashes, unpinned ML dependencies, and a multi-GB PyTorch build.
2. **It looks generic.** The frontend reads as a default AI-generated app.
3. **It recommends the wrong things.** Itera never recommends the courses people actually use (CS50x, CS50P, MIT OpenCourseWare), only covers tech, has no problem sets or books, and checking progress took about 38 seconds.

The owner's vision, in his words: *"an app where people can come and learn any skill, not just limited to tech… a clear path way and also help them track their progress."* Pathways should include free university courses, problem sets, and book recommendations. An optional AI chatbot should give further advice based on the learner's stats and background. Tracking should mean *recalling* what they learned, so that "when they look back at their track record they should be able to picture what they learned and when they learned."

Success looks like this: a learner leaves with a pathway they trust, built around real courses, practice and books. Learners who come back see a dated record of what they know, in their own words.

## 2. Goals, non-goals, anti-goals

**Goals**
- A pathway for any skill: ordered steps, each with its best material, practice, and a book to read alongside.
- Free university courses anchor the pathway whenever a suitable one exists.
- Every link is checked and every book is a real catalogue entry.
- Recall-based progress: explain the step in your own words, then check yourself against the step's key points. Optional AI feedback. A dated journal. Optional spaced review with the index-card box.
- An optional guide chatbot that suggests further sources from the learner's background and progress.
- No sign-up needed to get a pathway.
- Fast, light, and a reliable fresh setup on Windows.
- The index-card look (direction B), implemented with craft.

**Non-goals**
- Hosting course content, video players, or in-app exercises. Learning happens on the course sites; Itera is the map and the journal.
- Non-English resources (English only, as already decided).
- Deploying to the cloud (out of scope, same as Echelon).
- Social features, leaderboards, streaks, or gamification points.

**Anti-goals** (count as failure even if the app technically works)
- A recommended link that is dead, or a book that doesn't exist.
- Progress that is just ticked checkboxes, with nothing the learner can read back.
- Forcing sign-up or an AI key before a learner sees any value.
- Ruled-card decoration on every surface until the look becomes a costume.

## 3. Constraints

- **Stack continuity where it helps.** Backend: FastAPI + SQLAlchemy async + Alembic + Postgres. Frontend: React 19 + Vite. LLM: Groq by default, with Ollama optional. The existing English-only YouTube search (`resource_search.py`, rules v3) is kept.
- **Removed:** ChromaDB, sentence-transformers and PyTorch. Nginx stays only to serve the built frontend.
- Must run with `docker compose up` on a fresh Windows PC with no `make`, no manual migration step, and no port 80.
- Repo rules: commits authored by xK3yx, with no AI trailers. Conventional commits. Public docs keep the academic origin generic.
- The internship origin stays explainable: the owner must be able to justify every mechanism.

## 4. Approaches considered

| | Approach | Trade-off |
|---|---|---|
| A | **AI-generated pathways with verified links.** The model writes every pathway, and resources are searched and checked. | Fast to build and covers any skill, but misses the canonical courses. This is the current failure. |
| B | **Curated catalogue only.** Hand-picked pathways per skill. | Highest trust, but covers only what was curated, which contradicts "any skill". |
| **C** | **Anchored hybrid (chosen).** Match the request against a curated catalogue of free university courses. When a course fits, the pathway follows that course's units and uses its own problem sets. When none fits, the AI writes an outline. Either way, every resource is verified and books come from a real catalogue. | More work than A, but it gives trusted anchors where they matter most and coverage everywhere else. |

The owner picked C. Grading is "both": an instant self-check by default, plus optional AI feedback grounded in the topic's key points.

## 5. The design

### 5.1 Pathway engine

**Input.** One sentence about what to learn (e.g. "Python", "music theory for guitar", "bookkeeping for my small business"), plus optional extras: what you already know, hours per week, and goal. There's no profile form and no tech-stack fields.

**Step 1: match.** Normalise the request to a skill. Look it up in the **course catalogue**, a committed data file `itera-backend/data/catalogue/courses.yaml`. Matching runs in this order: exact skill tag, alias tag, then fuzzy match (reuse `fuzzy_match.py`, threshold 90). Only when none of these match, one LLM call picks among the top 10 candidates or answers "none". A match means **anchored**; otherwise the pathway is **generated**.

Each catalogue course has: id, title, institution, URL, licence/cost note ("free to audit"), skill tags and aliases, level, prerequisites (other course ids), and an ordered list of units. Each unit has a title, a URL, estimated hours, problem sets (name + URL), and 3 to 6 **key points**.

**Step 2a: anchored pathway.** Steps = the course's units, in order. Each step carries the unit lecture, the unit's problem sets, and key points taken straight from the catalogue. No AI is needed, so this works with no LLM key and returns in under 2 seconds.

**Step 2b: generated pathway.** One LLM call returns 6 to 12 ordered steps, each with a title, a one-line goal, estimated hours, and 3 to 6 key points. Then each step gets its material:
- If the step's topic matches a catalogue unit, that unit's material is used.
- The same outline call proposes up to 2 reading links per step, preferring official documentation, open textbooks and open-courseware pages. These pass `verify_url()`, and any that fail are dropped.
- One YouTube video is added per step through the existing English search when `YOUTUBE_API_KEY` is set and quota remains. Results are cached per topic in `resource_cache`.

With no YouTube key, or when the quota is used up, a step still has its verified reading links. If a step ends up with no verified material at all, it shows its key points and a note that no checked resource was found. Steps stream to the client as each is ready, so the learner sees the first card in under 10 seconds.

**Step 3: books.** See 5.3.

**Step 4: practice.** Anchored pathways use the course's own problem sets. Generated steps get practice from `data/catalogue/practice.yaml`, a curated map from skill tags to practice platforms with a URL per platform (e.g. Exercism tracks, Project Euler, Kaggle Learn, Khan Academy exercises, musictheory.net exercises). A step can have none: practice appears only where the skill has it.

**Several matches.** An anchored pathway follows exactly one primary course. When several courses match, the matcher picks by `priority` (a catalogue field, lower = preferred) among courses whose level fits the learner's stated background. A course may name a `next` course; the pathway ends with a "Where to go next" card linking it. *(My call.)*

**Snapshot.** A pathway **copies** its steps, key points and resources at build time. It doesn't point at the catalogue, so later catalogue edits never rewrite existing pathways, journal entries or review boxes. A signed-in user who opens someone else's pathway can read it, and can choose "Track this pathway", which makes their own copy. *(My call.)*

**Prerequisites.** If the anchor course lists prerequisites the learner hasn't claimed (from "what you already know"), the pathway opens with a short "before you start" note linking those courses. Itera does not silently splice them in.

**Catalogue scope (initial, owner's decision).** About 12 fully detailed courses spread across fields (at least programming, CS, maths, data/AI, music, a language, business/finance and writing), plus the practice map. Skills outside the catalogue get generated pathways. The catalogue grows later, one reviewed batch at a time. Claude drafts the catalogue from public course pages, with every URL checked. **Owner STOP:** the owner approves the catalogue before it ships. Selection rules: free to audit, English, from a university or an established open-courseware programme, stable URLs, and a clear unit structure.

### 5.2 Verification

- Every URL shown to a learner (course, unit, problem set, practice, video, guide suggestion) passes `verify_url()`: a HEAD request, falling back to GET, with redirects followed and a 5 s timeout. It passes on a final 2xx status, and fails on 4xx/5xx or on known soft-404 patterns (YouTube "video unavailable", the target's empty search page).
- Results are cached in the `link_checks` table (URL, status, checked_at) for 7 days. The existing refresh script re-checks catalogue URLs. A CI job runs it over the catalogue weekly and fails on dead links.
- A failed link is never shown. If an anchored unit's lecture link is dead, the step shows the course's main page and a note.
- **When checks run** *(my call)*: at build time, for every link in the new pathway. Catalogue links checked within 7 days are trusted, so anchored builds stay under 2 s. When a learner opens a pathway, nothing blocks on a check. A background sweep in the API process (an asyncio task started by bootstrap, once a day) re-checks stored links older than 7 days and hides any that died, falling back as above.

### 5.3 Books

- Candidate titles come from: (a) the catalogue course's listed readings when anchored, and (b) one LLM call proposing up to 6 title + author pairs for the skill.
- Each candidate is confirmed against the **Open Library Search API** (free, no key), matching on title + author (fuzzy ≥ 90). Unconfirmed candidates are dropped, never shown. The stored record has the Open Library work key, title, authors, first publish year, cover id (cover from `covers.openlibrary.org`), and an Open Library link.
- Each pathway shows up to 4 books, and each step can have one "read alongside" book with a chapter note when anchored readings give one.
- Results are cached per skill in `book_cache` for 30 days.

### 5.3b Formal routes (added 2026-12-07)

Some skills can't be learned to a working level from courses alone, because practising them needs a degree, an apprenticeship or a licence (law, nursing, medicine, pharmacy, architecture, licensed engineering, teaching, social work, accounting, electrical work, plumbing, welding and similar). For these, the pathway opens with a **Formal route** card before the first step, so a learner knows the real route up front and uses the free courses to explore or prepare.

- **Data:** a curated, committed `itera-backend/data/catalogue/formal_routes.yaml`, about 20 entries. Each entry has:
  - `id`, `tags`, `aliases` (matched like the course catalogue: exact tag → alias → fuzzy ≥ 90; no LLM);
  - `gated` (true = a credential is normally required to practise);
  - `summary` (one plain sentence);
  - `ladder` (steps in the owner's terms: diploma / associate degree, foundation / pre-university, bachelor's with specialisations, master's, professional degree, PhD, apprenticeship, on-the-job training);
  - `naming_notes` (international differences, e.g. law is an undergraduate LLB in the UK, Bangladesh and Malaysia but a postgraduate JD in the US);
  - `licence_note` (only where a licence is usual: "many countries require … check the rules where you'll work");
  - `sources` (verified links, e.g. O*NET OnLine's education and apprenticeship pages for the matching occupation).
- **Never specific universities or programmes,** only degree levels and fields of study (the owner's decision: institution data goes stale, and admission can't be promised).
- **Drafted by Claude** from O*NET's education data, its degree-programme (CIP) and apprenticeship (RAPIDS) crosswalks, and official public pages. The **owner reviews it** together with the course catalogue (the same Owner STOP).
- **Display:** a Formal route card at the top of the pathway, before step 1 (it's not a step, and it has no recall). Its footer reads "Routes and names differ by country." Non-gated skills that match an entry (e.g. "computer science") show it collapsed as "Want this formally?" instead.
- **No job links in Itera** (that belongs to Echelon).
- **Fit with the index-card world (direction B):**
  - **Not a card:** the Formal route is not a step card, so it has **no ruled lines and no red top rule**. Red is reserved for the recall action, and the restraint rule keeps ruled lines to the step and recall cards. It's a plain white panel with the standard border, a heading in the blue rail colour, placed between the pathway header and the step tabs.
  - **Outside the progress system:** it isn't dealt as a card on the Building screen, isn't in the step tabs, the review box or the "N of M recalled" count, and has no "Recall this card" action.
  - **Type:** durations and levels set in Courier Prime, like the app's other counts and dates, e.g. "about 4–5 years (US programmes)"; text in Karla.
  - **Motion:** none. The card flip stays the app's one motion.
  - **Open or closed:** gated routes start open on the first visit and remember being closed. "Want this formally?" is a single collapsed row. On phones it sits below the "3 due" bar, collapsed by default.
  - **Print view:** included, before step 1.

### 5.4 Key points and recall (progress)

Every step has 3 to 6 key points: from the catalogue (anchored) or from the outline call (generated). They are stored on the step in Postgres. Nothing is embedded and no vector store is used.

**The recall flow** (the "Recall this card" action):
1. **Front of the card:** "Explain *Loops* in your own words." A text area, with an optional "what did you build or solve?" line.
2. **Flip:** the back shows the step's key points next to what the learner wrote.
3. **Self-check:** *Got it · Partly · Missed*. This is instant and needs no AI.
4. **Optional:** "Get feedback" makes one LLM call with the key points and the entry. It returns which key points were covered, which were missed, and one sentence of advice. The call is grounded in the key points only. Target < 6 s.
5. **Saved** as a journal entry: date, step, the learner's text, self-check result, and AI feedback if requested.

**Review box (Leitner).** A step enters box 1 at its first recall. The boxes come back after: box 1 = 1 day, box 2 = 3 days, box 3 = 1 week, box 4 = 1 month. *Got it* moves the card right by one box, *Partly* keeps it in place, *Missed* sends it to box 1. A *Got it* in box 4 marks the card **learned**: it leaves the review rotation but stays in the journal and on the pathway with its date stamp (nothing disappears). Spaced review is on by default but can be switched off per pathway. When it's off, recall still writes the journal.

**Journal.** All entries across pathways, newest first, grouped by month. Each entry shows the date, pathway, step, the learner's words, and the self-check mark. Filter by pathway. This is the "picture what you learned and when" view.

**Step state.** A step is *not started*, *current*, *recalled* (has ≥ 1 entry marked Got it or Partly; a step with only Missed entries is not recalled and can still be current), or *learned*. The same rule gives "N of M recalled" and the counts on My pathways. Ticking a problem set is a separate checklist and never counts as recall.

### 5.5 The guide (optional chatbot)

- Shown as "Ask the guide" in the top bar, opening a side panel. It's hidden when no LLM is configured.
- Context sent: the learner's stated background, the pathway and step states, and recent self-check results (e.g. "Missed: conditionals twice"). It does not send journal text unless the learner ticks "include my notes".
- It may suggest resources. Every suggested link passes `verify_url()`, and every suggested book passes Open Library confirmation, before display. Anything unverifiable is shown as plain text marked "not verified" with no link.
- Responses are streamed (SSE). Conversations are stored per pathway (reuse the existing `message`/`session` models, adapted).

### 5.6 Accounts and anonymous pathways

- Anyone can create a pathway. It gets a random 22-character public id. The browser stores the ids it created in localStorage.
- A pathway page works without an account: read the steps, tick problem sets (stored in localStorage), and print. A print stylesheet renders the whole pathway, books included, as a clean document.
- Recall, journal, review and the guide need an account. Signing up claims the anonymous pathways listed in localStorage.
- Auth stays email + password with JWT (existing code). Admin routes stay.
- Anonymous pathways with no owner are deleted after 90 days.

### 5.7 Setup, reliability and speed

- `docker-compose.yml` moves to the repo root. Ports come from `.env`: `WEB_PORT` (default 8080) and `API_PORT` (default 8000). Postgres is not published to the host. A `docker-compose.dev.yml` provides hot reload.
- Backend start = `app/bootstrap.py`: wait for the database, run `alembic upgrade head`, load or refresh the catalogue into Postgres when its file hash changes, then start uvicorn. No manual migration step.
- Settings: BOM/CRLF-safe `.env` reading and readable errors for missing values. `SECRET_KEY`/`JWT_SECRET_KEY` are auto-generated into a git-ignored `.env.local` on first run when they are still "change-me". The app starts without `GROQ_API_KEY` or `YOUTUBE_API_KEY` and shows what's limited.
- Dependencies pinned with uv lockfiles. Remove `chromadb`, `sentence-transformers` and the `openai>=` floor pin. `.gitattributes` forces LF on shell scripts.
- `doctor.ps1` / `doctor.sh` check Docker, ports, `.env`, and API health, with plain-English fixes.
- **Data:** this is a breaking rebuild. A migration drops the old roadmap, knowledge-base and enrollment tables. Users are kept.
- **Targets:**

| Measure | Target |
|---|---|
| Anchored pathway | < 2 s |
| Generated pathway, first step visible | < 10 s |
| Recall save | < 300 ms |
| AI feedback | < 6 s |
| Backend image | < 400 MB |
| Frontend JS | < 200 KB gzipped |
| Cold `docker compose up` to usable | < 3 min on a typical laptop |

A `scripts/bench.py` measures the API targets.

### 5.8 Frontend: direction B, the index-card review box

**Mode:** Operate (app UI). The world lends type, palette, density and one signature move. Navigation and controls stay standard. Tokens are in `docs/design/itera-mockups/README.md`: blue rail `#1d3a8a`, ink `#1b2230`, steel ground `#e9edf2`, white cards with a `#d6303a` top rule, ruled lines `#b8cbe8`, Karla + Courier Prime.

**Dark theme (owner's decision, 2026-12-22):** the app has light and dark themes and follows the device until the learner picks one. Dark tokens and the board `CardsDark.dc.html` are in the same folder. Print is always light.

**Signature:** the review box. Cards move right on recall. The card flip in the recall flow is the one big motion (a single 3D flip of about 400 ms, replaced by a crossfade under `prefers-reduced-motion`).

**Restraint rule:** ruled lines appear only on card bodies (the step card and the recall card). Everything else is plain surfaces.

**Screens:**
1. **Start:** one input, "What do you want to learn?", with optional extras collapsed and a few example skills from different fields.
2. **Building:** cards are dealt into the pathway as steps arrive (generated), or instantly (anchored).
3. **Pathway** (the `Cards.dc.html` board): step tabs, the current step card (watch / read / practice / problem sets), "Recall this card", and the review box panel. A "Books" section sits under the card. A "before you start" note appears when prerequisites apply.
4. **Recall:** the front/flip/self-check card, with optional feedback.
5. **Review session:** due cards one at a time, from all pathways.
6. **Journal.**
7. **My pathways:** the list, with recalled/learned counts.
8. **Guide panel.**
9. **Sign in / sign up.**
10. **Print view.**

Layouts are responsive down to 360 px. On phones the review box collapses into a "3 due" bar above the card.

**Stack:** React 19 + Vite + React Router 7, plus TanStack Query for server state. Tailwind 4 with the tokens in `@theme`. Zustand is kept only for auth. Fonts are self-hosted with `@fontsource`.

**Accessibility:** WCAG 2.1 AA contrast (checked for every token pair used for text), keyboard-operable card flip and self-check, and every state carried by a label as well as by colour.

### 5.9 Phases

1. **Setup and speed:** compose at the root, ports, bootstrap, settings, lockfiles, removing Chroma/torch (recall temporarily uses self-check only), doctor, CI image builds, and a Windows fresh-clone acceptance check.
2. **Pathway engine:** catalogue schema and loader, drafting the catalogue (**owner STOP**), matcher, anchored and generated builders, verification, books, practice, anonymous pathways and claiming, streaming, and the data-drop migration.
3. **Progress and guide:** key points, recall, self-check, AI feedback, Leitner box, journal, review session API, and the guide with verified suggestions.
4. **Frontend:** direction B across all screens, print view, responsive, accessibility. Run impeccable's critique and polish before merge.

Each phase is its own plan and its own PR, merged into a long-lived `rebuild` integration branch. `main` stays on the current working app until phase 4 is accepted, then `rebuild` merges to `main` in one PR. Phases may leave the UI partial on `rebuild`; no compatibility layers are built. *(My call.)*

**Windows acceptance** *(my call)*: run on the owner's Windows laptop (fresh clone, `docker compose up`, `doctor.ps1`, then create a pathway). The owner signs off.

## 6. Decisions

**Owner's decisions:**
- Approach C (anchored hybrid).
- Grading = instant self-check plus optional grounded AI feedback.
- Direction B, the index-card review box.
- Any field, English only.
- An optional chatbot.
- Books, problem sets, free university courses.
- No sign-up to get a pathway.
- Mechanisms free to change.
- Catalogue starts with ~12 fully detailed courses and grows later.

**My calls** (the owner can overrule any):
- Catalogue as a committed YAML file, Claude drafts it and the owner approves.
- Open Library for books.
- Key points in Postgres, with no embeddings.
- Leitner intervals of 1 d / 3 d / 1 wk / 1 mo, with "learned" after box 4.
- Spaced review on by default.
- Anchored pathways need no LLM.
- The guide gets journal text only by opt-in.
- Anonymous pathways expire after 90 days.
- Old roadmap data is dropped (users are kept).
- Ports 8080/8000.
- TanStack Query + Tailwind 4.
- Ruled lines only on card bodies.
- Generated steps: verified reading links from the outline call, plus YouTube when a key and quota exist.
- Pathways copy their steps (no live link to the catalogue). "Track this pathway" makes your own copy.
- One primary course per anchored pathway, picked by `priority` and level, with an optional "next" course.
- Links checked at build time, plus a daily background sweep.
- Phases merge into a `rebuild` branch, and `main` stays working until phase 4.
- Windows acceptance on your laptop, with your sign-off.

## 7. Left to the builder

- Exact table and column names, API route shapes, and component structure.
- Soft-404 patterns per site.
- Wording of the LLM prompts, within the stated contracts.
- Which practice platforms map to which tags, within the selection rules (the owner reviews them with the catalogue).
- Copy, within PRODUCT.md's principles. No invented numbers or testimonials.
