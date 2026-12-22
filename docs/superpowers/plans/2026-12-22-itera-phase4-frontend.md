# Itera Phase 4: Frontend Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use anthropic-skills:lean-plan-execution with superpowers:executing-plans: do the tasks yourself in this session, one at a time, no implementer subagents. For every visual task also load `impeccable` and read its craft floor before editing UI. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the old roadmap frontend with the index-card interface: start, building, pathway, recall, review, journal, my pathways, guide, sign-in and print, on the phase 2 and 3 APIs.

**Architecture:** A React single-page app where the URL holds the place (pathway, step, recall), TanStack Query holds server state, Zustand holds only the sign-in, and localStorage holds what an anonymous visitor did. One small `fetch` client handles JSON and one SSE reader handles both streams (pathway build and guide). Three small backend additions fill gaps the screens need.

**Tech Stack:** React 19, Vite 7 (already installed; don't upgrade), React Router 7, TanStack Query 5, Tailwind 4 (`@tailwindcss/vite`), Zustand 5, `@fontsource/karla`, `@fontsource/courier-prime`, Vitest + Testing Library. Dev only: `@playwright/test`, `@axe-core/playwright`. JavaScript, as today. Remove `axios`, `autoprefixer`, `postcss`, `tailwindcss` 3.

**Spec:** `docs/superpowers/specs/2026-12-06-itera-rebuild-design.md` (5.3b display rules, 5.4, 5.5, 5.6, 5.7 targets, 5.8), `PRODUCT.md`, and `docs/design/itera-mockups/` (`Cards.dc.html`, `CardsDark.dc.html` and `README.md`; the other boards were not chosen).

## Sessions

One fresh Claude Code session each. End every session by pushing, updating `docs/superpowers/plans/phase4-progress.md`, and reporting with screenshots of its screens at 1280 and 360 px in light, and at 1280 px in dark (one batch, at the end).

- **A:** Tasks 1–4 (API gaps, foundation, sign-in, start and building).
- **B:** Tasks 5–6 (pathway screen, my pathways). **Owner STOP: the look is approved here, before the other screens copy it.**
- **C:** Tasks 7–8 (recall, review, journal).
- **D:** Tasks 9–11 (guide, print, clean-up and README).
- **E:** Task 12 (critique, polish, end-to-end, review). **Owner STOP before the PR.**

## Global Constraints

- Branch `phase4/frontend` from `rebuild`; PR back into `rebuild`. Commits authored by xK3yx, no AI trailers, conventional commits.
- **Light and dark themes.** Both token tables are in `docs/design/itera-mockups/README.md`. Components use token names only (`bg-surface`, `text-ink`), never a hex value or a `dark:` variant, so every screen gets both. Print is always light.
- **Light tokens:** rail `#1d3a8a` (hover `#132a66`), ink `#1b2230`, secondary `#4a5568`, ground `#e9edf2`, surface `#ffffff`, border `#c3ccd8`, inactive tab `#dfe4ec`, ruled line `#b8cbe8`, red `#d6303a`, due tint `#fbe3e5`. Karla 400/500/700 for the interface; Courier Prime 400/700 for dates, counts and durations.
- **Two light tokens added for AA contrast** (measured): red text is 4.11:1 on the ground and 3.97:1 on the due tint, so red is only a fill, a rule, or text on white (4.84:1); red text elsewhere uses `red-ink` `#b3202a`. The border colour is 1.62:1 on white, too faint for a form field, so inputs use `field` `#667388`.
- **Restraint rule:** ruled lines appear only on the step card and the recall card. Red is only the card's top rule, the recall action and "due". The Formal route panel has neither.
- **One motion:** the recall flip (3D, about 400 ms), a crossfade under `prefers-reduced-motion`. Hover and focus colour changes are fine; nothing else moves.
- No streaks, points, confetti or gamified wording. No invented numbers or testimonials.
- WCAG 2.1 AA. Every state has a text label as well as a colour. Everything works by keyboard, with a visible focus ring. Works from 360 px wide with no sideways scrolling.
- Initial JS under 200 KB gzipped. Recall, review, journal, guide and print are lazy routes.
- Copy is plain and short. Sentence case. Errors say what happened and what to do next.

## Decisions made in this plan (the owner can overrule any)

- **The review box counts all cards per box, with the due part tinted.** The mockup labels box 1 "Today", but a card enters box 1 for a day, so box 1 also holds cards due tomorrow. The columns are labelled 1 day, 3 days, 1 week, 1 month.
- **"Due today" means due by the end of the learner's day.** The API compares with this minute, so a card recalled at 8 pm would not show until 8 pm the next evening.
- **Step tabs are links with their own URLs.** Linear Algebra has 32 steps, so a window of five is shown plus an "All steps" list.
- **The journal groups months in the learner's time zone.** The API groups by UTC.
- **The theme follows the device until the learner picks one.** The top bar has a theme menu: Device, Light, Dark. The choice is remembered on this device.
- **Sign-in lasts 30 days** (was 24 hours): `JWT_EXPIRE_MINUTES=43200`.
- **The guide button appears only on a pathway you own**, since every conversation belongs to one pathway.
- **Not in this phase:** rate limits, link-check limits and hosting. They get their own hosting plan after `main` is updated, as Echelon did.

## Review Focus

1. **The sign-in expires while a learner is writing a recall:** the text survives, sign-in returns to the same card, and nothing is lost. Test in Task 7.
2. **Refresh, or open the link on another device, while a pathway is building:** the page picks up the saved steps and carries on. Test in Task 4.
3. **A private window or full storage where localStorage throws:** the app still works; only the "remembered on this device" parts are lost. Test in Task 2.
4. **A learner double-clicks a self-check mark, or the save fails:** one journal entry, never two; on failure the text and the choice stay with a retry. Test in Task 7.
5. **Long or unusual content** (32 steps, a 90-character step title, a step with no resources, Chinese text): the layout holds at 360 px and nothing is cut off without a way to read it. Test in Tasks 5 and 12.

## File structure

```
itera-frontend/src/
  main.jsx, App.jsx (routes only), index.css (tokens, ruled lines, flip, print)
  lib/      api.js  sse.js  storage.js  dates.js  theme.js  richText.jsx
  store/    authStore.js
  hooks/    usePathway.js  useProgress.js  useBuildStream.js  useGuide.js
  ui/       Button.jsx  Field.jsx  Notice.jsx  Panel.jsx  Shell.jsx  ThemeMenu.jsx  TopBar.jsx
  features/
    start/    StartPage.jsx
    pathway/  PathwayPage.jsx BuildingView.jsx StepNav.jsx StepCard.jsx FormalRoute.jsx Books.jsx ReviewBox.jsx MyPathwaysPage.jsx
    recall/   RecallCard.jsx RecallPage.jsx ReviewPage.jsx Feedback.jsx
    journal/  JournalPage.jsx
    guide/    GuidePanel.jsx
    print/    PrintPage.jsx
    auth/     SignInPage.jsx SignUpPage.jsx claim.js
  tests/    one file per feature, plus setup.js and fakeApi.js
itera-frontend/e2e/  learner.spec.js  shots.js
```

Routes: `/` · `/p/:pid` · `/p/:pid/step/:n` · `/p/:pid/step/:n/recall` · `/p/:pid/print` · `/pathways` · `/review` · `/journal` · `/signin?next=` · `/signup?next=`. `next` accepts only a path starting with a single `/`.

---

### Task 1: API gaps

**Files:**
- Modify: `itera-backend/app/progress/service.py`, `itera-backend/app/routers/progress.py`, `itera-backend/app/routers/pathways.py`, `itera-backend/app/config.py`, `.env.example`, `itera-frontend/nginx.conf`
- Test: `itera-backend/tests/test_review.py`, `itera-backend/tests/test_pathways_api.py`

**Interfaces (additions; existing fields unchanged):**
- `GET /api/progress/review/due?limit=&by=<iso>`: `by` moves the cut-off from now to that moment, capped at now + 24 h; earlier than now counts as now. The response gains `total_due: int`, `learned: int` and `boxes: [{box: 1..4, cards: int, due: int}]` (always four rows, over every pathway with review on, learned cards excluded).
- `GET /api/pathways/` items gain `skill`, `recalled` (distinct steps with an entry), `learned`, `due` (due now; 0 when review is off).
- `jwt_expire_minutes` default and `.env.example`: `43200`.
- nginx: gzip on for JS, CSS, SVG and JSON; never for `text/event-stream`.

- [ ] **Step 1: Write failing tests:**
  - a card due in 6 hours is absent without `by`, present with `by = now + 8 h`, and absent with `by = now + 40 h` for a card due in 30 h (the cap)
  - `boxes` has four rows, counts due separately, skips learned cards and pathways with review off; `total_due` counts past `limit`
  - the list gives `recalled=2, learned=1` for two recalled steps, one of them learned, after three entries; another user's entries don't count
- [ ] **Step 2–4:** FAIL → implement → PASS (full suite with `TEST_POSTGRES_URL`).
- [ ] **Step 5: Commit** `feat: review box counts and pathway progress totals`

### Task 2: Foundation

**Files:**
- Create: `DESIGN.md` (repo root), everything in `src/lib/` except `richText.jsx`, everything in `src/ui/`, `src/tests/fakeApi.js`, `public/icon.svg`
- Modify: `package.json`, `vite.config.js`, `index.html`, `src/main.jsx`, `src/App.jsx`, `src/index.css`
- Delete: `src/pages/`, `src/components/`, `src/App.css`, `src/services/`, `src/store/themeStore.js`, `src/assets/`, `src/utils/`, `public/vite.svg`, `tailwind.config.js`, `postcss.config.js`, `SPRINT2_REVIEW.md`, the two old tests
- Test: `src/tests/api.test.js`, `src/tests/storage.test.js`, `src/tests/theme.test.jsx`, `src/tests/tokens.test.js`, `src/tests/shell.test.jsx`

**Interfaces:**
- `api.js`: `async api(path, {method, body, signal}) -> data`. Throws `ApiError {status, message}`; `message` is the API's `detail` (joined when it is a list) or "Can't reach Itera. Check that it's running, then try again." when the request never arrived. Adds the bearer token when signed in. On a 401 from anything but sign-in, clears the token and throws; it does not navigate.
- `sse.js`: `async *sse(path, {method, body, signal})` yields `{type, ...data}` for each event and ignores comment lines. Used for both streams.
- `storage.js`: `read(key, fallback)`, `write(key, value) -> boolean`; both swallow storage errors. Keys: `itera-pathways` (`[{id, title, created_at}]`, newest first, at most 50, the claim limit), `itera-checks` (`{pid: {step_id: [int]}}`), `itera-draft:<step_id>` (`{text, built}`), `itera-route-closed` (`[pid]`).
- `dates.js`: `endOfToday()`, `dayLabel(iso)` ("Today", "Tomorrow", "25 December", with the year when it isn't this one), `monthLabel(iso)`, `hoursLabel(h)` ("about 8 h").
- `theme.js`: `getTheme() -> "device"|"light"|"dark"`, `setTheme(choice)`; key `itera-theme`. The resolved theme is `data-theme="light|dark"` on `<html>`, with `color-scheme` and the `theme-color` meta to match, and it follows the device live while the choice is "device". A small inline script in `index.html` sets it before first paint, so dark never flashes white.
- `index.css`: token values as CSS variables under `[data-theme=light]` and `[data-theme=dark]`, exposed to Tailwind with `@theme inline`. Selection, caret and focus ring are themed too.
- `Shell` = `TopBar` + main landmark + skip link. `TopBar`: Itera, Pathways, Journal, Review box (with the due count as text, e.g. "Review box, 3 due"), the theme menu, sign in or the account menu; a menu button under 720 px.
- `DESIGN.md`: the tokens and rules from Global Constraints and the mockups README, in Impeccable's format. One page.
- `icon.svg`: a white card with the red top rule on a blue square. Page title: "Itera: a learning pathway for any skill".

- [ ] **Step 1: Write failing tests:**
  - `api` sends the token, returns JSON, turns a `detail` string and a `detail` list into a message, and gives the "Can't reach Itera" message on a network error; a 401 clears the token
  - `sse` handles an event split across two chunks, two events in one chunk, and `: ping`
  - **Review Focus 3:** with `localStorage.getItem` and `setItem` throwing, `read` returns the fallback, `write` returns false, and the shell renders
  - the theme follows the device by default, a choice wins over the device and survives a reload, and a blocked localStorage still applies the choice for the visit
  - `tokens.test.js` reads both token sets from `index.css` and checks contrast: text pairs at least 4.5:1, field borders and the focus ring at least 3:1
  - the top bar marks the current page with `aria-current` and the skip link moves focus to main
- [ ] **Step 2–4:** FAIL → implement → PASS; `npm run lint` and `npm run build` clean.
- [ ] **Step 5: Commit** `feat: index-card foundation, API client and shell`

### Task 3: Sign-in and claiming

**Files:**
- Create: `src/features/auth/*`
- Modify: `src/store/authStore.js`
- Test: `src/tests/auth.test.jsx`

**Interfaces:**
- `authStore`: `{user, token, signIn(email, password), signUp(email, username, password), signOut()}`, persisted as `itera-auth` (existing key, so current sessions survive). Sign-out clears the query cache.
- `claim.js`: `async claimLocal()`, after every sign-in and sign-up: `POST /api/pathways/claim` with the stored ids, then `POST /api/progress/pathways/{pid}/checks/import` for each claimed pathway that has ticks, then remove only the claimed ids and their ticks from storage. A failure here never blocks sign-in; the ids stay for next time.
- Both pages go to `next` afterwards, or `/pathways`. When `next` is a recall, the page says "Sign in to save what you recall. Your pathway comes with you."

- [ ] **Step 1: Write failing tests:**
  - sign-up claims two stored pathways, imports the ticks of the one that has them, clears both from storage and lands on `next`
  - a claim that fails still signs in and keeps the stored ids; ids the server didn't claim stay
  - `next=https://evil.example` and `next=//evil.example` go to `/pathways`
  - a wrong password shows the API's message in an alert linked to the form, and keeps the email
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: sign-in that brings anonymous pathways along`

### Task 4: Start and building

**Files:**
- Create: `src/features/start/StartPage.jsx`, `src/features/pathway/BuildingView.jsx`, `src/hooks/useBuildStream.js`, `src/hooks/usePathway.js`
- Test: `src/tests/start.test.jsx`, `src/tests/building.test.jsx`

**Interfaces:**
- `StartPage`: one field, "What do you want to learn?"; a collapsed "Add details" with what you already know (≤ 500), hours a week (1–60), weeks (1–104) and goal (≤ 200); example skills as buttons that fill the field ("Python", "Music theory for guitar", "Bookkeeping", "Watercolour painting"). Submits `POST /api/pathways/`, stores the id when signed out, and goes to `/p/:pid`. A returning visitor with stored or owned pathways also sees "Carry on" with the latest one.
- `useBuildStream(pid, enabled)`: reads `/api/pathways/{pid}/stream`, writes each step into the `['pathway', pid]` query cache by position, adds late books, and refetches the pathway on `done`. If the connection drops it refetches the pathway and reconnects after 2 s, at most 5 times, then shows a "Reload" notice.
- `BuildingView`: the title or skill, "N cards so far", and the cards that have arrived, in order, readable at once. No fake progress bar. `failed` shows the API's error with "Try again", which returns to the start page with the text kept.

- [ ] **Step 1: Write failing tests:**
  - submitting an example posts only the fields that were filled and navigates to the pathway
  - 503 with no LLM shows the API's message and keeps everything typed; 1 character is stopped before the request
  - steps arriving as 2, 1, 3 show in order 1, 2, 3; `done` switches to the pathway screen
  - **Review Focus 2:** opening `/p/:pid` with `status: "building"` and 3 saved steps shows them and appends the 4th from the stream; after a dropped connection it reconnects without repeating cards
  - `failed` shows the message and "Try again" keeps the text
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: start page and live pathway building`
- [ ] **Session A ends here.**

### Task 5: Pathway screen

**Files:**
- Create: `PathwayPage.jsx`, `StepNav.jsx`, `StepCard.jsx`, `FormalRoute.jsx`, `Books.jsx`, `ReviewBox.jsx` in `src/features/pathway/`, `src/hooks/useProgress.js`
- Test: `src/tests/pathway.test.jsx`

**Interfaces:**
- `/p/:pid` goes to the current step (from `progress`), or step 1.
- **Header:** "Learn {skill} · built around {title}" for anchored, "Learn {skill} · made for you" for generated; the title; "3 of 10 recalled" when owned; `budget_note` when present; Print; for a signed-in non-owner, "Track this pathway" (`POST /track`, then go to the copy).
- **StepNav:** a `nav` of links, five around the selected step, plus an "All steps" button that opens the full list with each step's state in words (Not started, Current, Recalled, Learned on 25 December). Under 720 px: "Step 3 of 32", Previous, Next and the same list.
- **StepCard** (follow `Cards.dc.html`: red top rule, ruled body, two columns, one column under 720 px): title, "step 2 · about 8 h", goal, then grouped links: Watch (`lecture`, `video`), Read (`reading`), Extra practice (`practice`), problem sets as checkboxes, and the read-alongside book with its `chapter_note`. These four kinds are the only ones the backend writes; an unknown one goes under Read. A resource `note` shows beside its link. Links open in a new tab and say so to screen readers. A step with no resources shows its key points and "We couldn't find a checked resource for this step."
- **Actions:** "Recall this card" (red) and "Next card". Signed out, or not the owner, recall goes to sign-in with `next` set to the recall page.
- **Ticks:** owners save with `PUT .../checks` (optimistic, rolled back with a notice on failure); anonymous visitors save to `itera-checks`.
- **Before you start** note above the nav; **Formal route** panel per spec 5.3b (blue heading, no ruled lines, no red; open first time when gated, remembers being closed; `formal_route_collapsed` gives the single "Want this formally?" row; collapsed on phones); **Books** under the card (covers from `covers.openlibrary.org`, hidden when missing; "Looking for books…" while `books_pending`); **Where to go next** after the last step.
- **ReviewBox** (right panel; a "3 due" bar above the card under 960 px): the four columns from `boxes` with counts as text, up to 5 due cards, "Start review (3 cards)", or "Nothing due. Next card on 25 December." Signed out: one sentence on what it does, and a sign-in link. Owners get a switch, "Spaced review for this pathway" (`PATCH`).

- [ ] **Step 1: Write failing tests:**
  - an anchored fixture shows its groups, note, problem sets and hours; a book with a `chapter_note` shows on its step
  - ticking saves for an owner and rolls back with a notice on a 500; for an anonymous visitor it survives a re-render
  - gated route open, then closed and remembered; collapsed route is one row; the panel sits before the step nav
  - **Review Focus 5:** 32 steps show five links and a full list with states in words; a step without resources shows its key points
  - an unknown pathway shows "We can't find this pathway" with a link to start; a non-owner sees Track and no progress
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** Compare a 1280×800 screenshot side by side with `Cards.dc.html` and fix what differs without a reason; then the dark theme against `CardsDark.dc.html`. **Commit** `feat: pathway screen with step cards and review box`

### Task 6: My pathways

**Files:**
- Create: `src/features/pathway/MyPathwaysPage.jsx`
- Test: `src/tests/myPathways.test.jsx`

**Interfaces:** Signed in: rows from `GET /api/pathways/` with the title, "3 of 10 recalled, 1 learned", "2 due", the date, and Delete behind a confirmation that says the journal entries go too. Signed out: the stored pathways, with "Saved on this device only. Sign in to keep them." Empty: one line and a link to start.

- [ ] **Step 1: Write failing tests:** counts in words; delete asks first, then removes the row, and cancel keeps it; the signed-out list comes from storage; a building or failed pathway says so.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: my pathways`
- [ ] **STOP: the owner reviews the screenshots and the running app** (start, building, pathway, my pathways, at 1280 and 360 px, light and dark) and approves the look or lists changes. One round of changes, then session C.

### Task 7: Recall

**Files:**
- Create: `src/features/recall/RecallCard.jsx`, `RecallPage.jsx`, `Feedback.jsx`
- Test: `src/tests/recall.test.jsx`

**Interfaces:**
- `RecallCard({step, pathwayId, onSaved})`, used by the recall page and the review session.
- **Front:** "Explain *Loops* in your own words." with a text area (1–4000, counter from 3500) and an optional "What did you build or solve?" (≤ 1000). "Flip the card" needs some text. The key points are not on the page, visually or for screen readers, until the flip.
- **Back:** the learner's words beside the key points, then "How did it go?" with *Got it*, *Partly*, *Missed*, each with a plain hint. "Back to my words" flips back.
- **Saved:** "Saved to your journal", where the card went ("Moves to the 3-day box. Back on 25 December.", "Learned. It leaves the review box and stays in your journal.", or nothing about boxes when review is off), then "Get feedback" (only when `GET /api/guide/available` is true) and "Next card".
- **Feedback:** each key point marked Covered or Missed in words, then the advice. Label: "AI feedback, based only on this step's key points."
- The draft is written to `itera-draft:<step_id>` as the learner types and removed only after a successful save. On a 401: "Your sign-in ended. Sign in and your words will be here.", with `next` set to this page.
- After the flip, focus moves to the back's heading; the hidden side is `inert`.

- [ ] **Step 1: Write failing tests:**
  - the key points aren't in the document before the flip; empty text can't flip and says why; focus lands on the back's heading
  - **Review Focus 4:** two quick clicks on *Got it* send one request; a 500 keeps the text and the chosen mark with "Try again", and one entry results
  - **Review Focus 1:** a 401 on save keeps the draft; returning to the page after sign-in restores both fields
  - the message for each of: moved right, stays, back to box 1, learned, review off
  - feedback shows covered and missed points; a 502 shows the API's message and the entry stays saved
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: recall card with flip, self-check and feedback`

### Task 8: Review session and journal

**Files:**
- Create: `src/features/recall/ReviewPage.jsx`, `src/features/journal/JournalPage.jsx`
- Test: `src/tests/review.test.jsx`, `src/tests/journal.test.jsx`

**Interfaces:**
- **Review:** due cards one at a time from all pathways ("Card 1 of 3 · Conditionals · CS50P") with `RecallCard`; `by = endOfToday()`. The queue is fixed at the start, so a *Missed* card doesn't come back in the same session; "Skip" moves a card to the end. It finishes with "Done for today", how many were recalled, and when the next card is due; if more than 20 were due, "Review the next 20".
- **Journal:** entries newest first under local month headings, each with the date, pathway, step, the learner's words, "What I built", the self-check in words, and any feedback behind "Show feedback". A pathway filter kept in the URL. "Show older" uses `next_before`. Long entries are shown in full. Empty: "Your journal fills up as you recall steps."

- [ ] **Step 1: Write failing tests:**
  - three due cards run in order; skip puts one last; a *Missed* card isn't repeated; the finish screen counts recalls and gives the next date; nothing due shows the next date straight away
  - an entry at `2026-12-31T20:00:00Z` appears under January 2027 in Asia/Dhaka
  - the filter survives a reload; "Show older" appends without repeats, joining a month split across two pages
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: review session and journal`
- [ ] **Session C ends here.**

### Task 9: Guide panel

**Files:**
- Create: `src/features/guide/GuidePanel.jsx`, `src/hooks/useGuide.js`, `src/lib/richText.jsx`
- Test: `src/tests/guide.test.jsx`

**Interfaces:**
- "Ask the guide" in the top bar, only on an owned, ready pathway when the guide is available. It opens a side panel (full screen under 720 px) that takes focus, closes with Escape and returns focus to the button.
- `useGuide(pid)`: loads the conversation, sends with `sse`, appends tokens, then attaches `links` and `books` from `done`. Send is disabled while a reply streams. An `error` event shows its message. A stream that ends without `done` or `error` shows "The connection dropped, so this reply wasn't saved. Ask again." and puts the question back in the box.
- "Include my notes", off by default, with "Sends your journal entries for this pathway to the AI."
- `richText(text, links) -> ReactNode`: paragraphs, `-` and `1.` lists, `**bold**`, `` `code` `` and URLs, including `[label](url)`. Built from React elements, never `dangerouslySetInnerHTML`. A URL is a link only when `links` marks it verified; otherwise it is text followed by "not verified". While streaming, no URL is a link. Books are listed under the reply, linked only when verified.
- Always visible under the box: "Links and books are checked. The advice is written by AI and can be wrong."

- [ ] **Step 1: Write failing tests:**
  - tokens show as they arrive and URLs become links only after `done`; a verified one is a link, an unverified one is text with "not verified", also in `[label](url)` form
  - `<img onerror>` in a reply shows as text; a `javascript:` URL is never a link
  - Send is disabled during a reply; a cut stream restores the question; Escape returns focus
  - the button is absent when the guide is unavailable, for a non-owner, and off pathway pages
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat: guide panel with verified suggestions`

### Task 10: Print view

**Files:**
- Create: `src/features/print/PrintPage.jsx`
- Modify: `src/index.css` (`@media print`)
- Test: `src/tests/print.test.jsx`

**Interfaces:** `/p/:pid/print`: a clean document with the title, budget note, before-you-start, formal route (open), every step with its goal, key points, resources with written-out URLs, problem sets with empty boxes, and the books. Black on white, no top bar, no ruled lines, light even when the app is dark, steps not split across pages where they fit, A4 and Letter. A "Print" button that doesn't print. Works signed out.

- [ ] **Step 1: Write failing tests:** all steps, key points, URLs and books are present, the formal route comes before step 1, and no navigation renders.
- [ ] **Step 2–4:** FAIL → implement → PASS; print CS50P to PDF with Playwright and look at it once.
- [ ] **Step 5: Commit** `feat: print view`

### Task 11: Clean-up and README

**Files:**
- Modify: `README.md`, `itera-backend/app/main.py` (version `4.0.0`, description), `.github/workflows/ci.yml`
- Create: `itera-frontend/scripts/check-size.js`

- [ ] **Step 1:** `check-size.js` fails when the initial JS (the entry and what it imports statically, from Vite's manifest) is over 200 KB gzipped; add it to CI after the build. Confirm it fails with the limit set to 1 KB.
- [ ] **Step 2:** Rewrite the README for the app as it is now: what it does, setup, keys and what works without them, architecture, tests. Describe the origin as an internship project, as PRODUCT.md does. Leave the demo image for Task 12. Remove dead frontend dependencies.
- [ ] **Step 3: Commit** `docs: README for the rebuilt app` and `ci: frontend size limit`
- [ ] **Session D ends here.**

### Task 12: Critique, polish and end-to-end. **Owner STOP**

**Files:**
- Create: `itera-frontend/e2e/learner.spec.js`, `itera-frontend/e2e/shots.js`, `docs/demo.gif` (replaces the old one)

- [ ] **Step 1:** Impeccable critique of every screen against `DESIGN.md` and the board, then one polish pass on what it finds. Report the findings that were left alone and why.
- [ ] **Step 2:** `learner.spec.js` against the docker compose stack, at 1280×800 and 360×740: signed out, build "Python" and tick a problem set; press Recall, sign up, land back on the recall card with the tick kept; recall, flip, *Got it*; check the journal and the review box; ask the guide one question; open the print view; sign out. On each screen, in both themes, run axe (no serious or critical issues) and assert there is no sideways scroll. **Review Focus 5:** repeat the pathway screen with Linear Algebra (32 steps) and Learning Chinese.
- [ ] **Step 3: Timing.** Five generated pathways with the owner's keys: the median first step visible is under 10 s. Phase 3 measured 17.8 s once. If the median fails, find the cause, one fix round, then report before and after.
- [ ] **Step 4:** Whole-branch review (one Sonnet reviewer), one fix round at most.
- [ ] **Step 5:** Record one README GIF (start, building, card, recall flip, review box), under 6 MB. Commit `test: learner journey end-to-end` and `docs: demo of the rebuilt app`.
- [ ] **STOP: the owner uses the app on his laptop and phone and says go/no-go.** On go: PR `phase4/frontend` → `rebuild`, titled `feat: index-card frontend`. After it merges, one PR `rebuild` → `main`, which the owner merges.

## Out of scope

- Public hosting, rate limits, link-check size and time limits (their own plan next).
- A profile page: the old profile fields and `/api/v1/users` routes stay unused.
- Password reset and email.
