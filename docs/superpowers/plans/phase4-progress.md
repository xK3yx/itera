# Phase 4 progress

Branch `phase4/frontend` (from `rebuild` at `532a5ce`). Updated 2026-12-22, end of session E2. The owner approved the look and sessions B2, C and E1. No PR.

## Done

| Task | Commit | Tests after |
|---|---|---|
| 1 Review box counts, pathway totals, 30-day sign-in, nginx gzip | `2d8e55a` | 448 backend (with `TEST_POSTGRES_URL`) |
| 2 Foundation: tokens, API and SSE clients, theme, shell | `0dac981` | 89 frontend |
| 3 Sign-in and claiming | `60eff5e` | 100 frontend |
| 4 Start page and live building | `7099e58` | 114 frontend |
| Owner: password rule (8 characters to 72 bytes, sign-up only) | `109046d` | |
| Owner: theme menu behind an icon button | `80f393b` | |
| Owner: "Carry on" and the device list skip failed pathways | `705a7b5` | |
| 5 Pathway screen and review box | `be47730` | 144 frontend |
| Owner: first-visit sentence and sample card | `16c32e9` | |
| 6 My pathways | `75fdaca` | 155 frontend, 455 backend |

Lint and build are clean. Initial JS is 91.5 KB gzipped.

## Session B2 (2026-12-22): owner's fixes before session C

Books found by main title and topped up from the skill's title search; five video results per search and no
repeats; exam-cram videos ranked last; the outline respects the learner's equipment, gives plain titles and a
hands-on task per step (stored as a problem set with `task: true` and no URL); `pool_pre_ping`; and the look
changes to tabs, the course line, the phone step control and Print, book years, the formal route, the start
sentence and field examples. 168 frontend and 493 backend tests pass (3 Postgres tests skipped), lint clean.

Real builds on a fresh stack: portrait photography 7.3 s to first card, 2 books; watercolour 10.0 s, 4 books
(4.5 s rebuilt with warm caches); nursing 5.3 s, 2 books; bookkeeping 0.1 s, 1 book. A database restart is
followed by 200s. The card on a 360 px phone starts at 372 px (was 481). Screenshots:
`Desktop\itera-phase4\session-b2`.

## Session C (2026-12-22)

Owner's fixes: problem-set words stay on a ruled row on touch screens (the sample card keeps single rows);
`bookkeeping` is no longer an alias of MIT 15.501, and the model is not offered that course for bookkeeping
(it still picked it by name); skills with a formal route get a prompt for reading, observation or paper tasks
only; the build-limit test waits on events (30 of 30 runs).

| Task | Commit |
|---|---|
| 7 Recall: card, flip, self-check, feedback | `c90b6c2`, rows on the back `ba7ea38` |
| 8 Review session and journal | `a695284` |

Due cards now carry `problem_sets` and journal entries `key_points`. 206 frontend tests; initial JS 101 KB
gzipped. Screenshots and a throwaway account: `Desktop\itera-phase4\session-c`.

Real run (Groq, Python pathway): sign-up from the recall button; an honest answer got 3 of 3 points covered and a
wrong one 0 of 3; three backdated cards reviewed with one skip and one miss; six journal entries. In Edge, reduced
motion gives a crossfade. Bookkeeping now builds as a generated pathway: 13 s, 6 steps (32 h), 4 books.

## Session D (2026-12-22)

| Work | Commit |
|---|---|
| Recall front written on ruled rows; the line above it goes once flipped | `d4d720f` (fixture fix `32d1b7b`) |
| A missed card is not a recalled card; the review says how many were missed | `9646158` |
| Feedback praises a full answer instead of advising | `e577ee4` |
| Paper-only tasks only where a formal route is gated `true` or `"sometimes"` | `cea5c25` |
| 9 Guide panel, with example questions | `3244e7e`, `b4c9c84` |
| 10 Print view | `6c40f4d`, `275db4c` |
| 11 README, API version 4.0.0, size check in CI | `b98b122`, `81dc8ac`, `e54ad72` |

236 frontend and 514 backend tests pass (3 Postgres tests skipped here), lint clean, initial JS 101.9 KB
gzipped. No frontend dependency was dead. Screenshots, PDFs and a throwaway account:
`Desktop\itera-phase4\session-d`.

Real run (Groq, Python pathway, signed in): the guide explained Loops with two CS50P links, both verified; its
one extra resource, an Exercism address, was marked not verified; an off-topic question was declined. Killing
the API mid-reply put the question back in the box. CS50P and a nursing pathway printed to PDF from the dark
theme: black on white, 4 and 5 pages, no step split.

## Session E1 (2026-12-22): guide fixes, Task 12 steps 1 and 2

| Work | Commit |
|---|---|
| The guide is told which step is open, and gets that step's links and the practice sites | `c7fd509` |
| A question asked again after a lost reply is kept once | `bf66d29` |
| Polish from the design critique of every screen, both themes | `104ac8b` |
| End-to-end learner test (`npm run e2e`) and screenshot script (`e2e/shots.js`) | `f6e4d17` |

242 frontend and 521 backend tests pass (none skipped), lint clean, initial JS 102.0 KB gzipped. The six
end-to-end tests pass at 1280x800 and 360x740 in both themes: no serious or critical axe findings, no sideways
scroll. Each run leaves two new accounts and some pathways in the stack's database. Screenshots before and
after: `Desktop\itera-phase4\session-e1`.

Real model, Loops open on CS50P: the simpler example linked week 2, Problem Set 2, Exercism and Codewars; "one
more free resource" gave the Python docs' control-flow page. All verified; no other step's lesson.

Critique, left alone: on a phone the card starts well below the fold (order approved in B2); the line above the
title is in the approved board; long titles are cut in the step tabs; the guide panel covers the review box on
desktop; the no-model message names Groq and Ollama; "0 learned" in My pathways; empty ruled rows on short
cards; the tab title is the same on every screen.

## Session E2 (2026-12-22): two fixes, review, timing, README, GIF

| Work | Commit |
|---|---|
| Each screen names its browser tab; "Unit N:" is left out when N is the step's number | `5e302db` |
| Review fixes: the guide on a hands-on step, exam-cram videos last, a tracked copy drops the author's background, signing out leaves the screen, no skip while saving | `ad6484c` |
| Ollama counts only with its model; a plain message when there is no AI; README | `cbddcdc` |
| `docs/demo.gif` (960x600, 21 s, 0.46 MB) near the top of the README | `16d549e` |

529 backend tests pass (with `TEST_POSTGRES_URL`, none skipped), 262 frontend, lint and build clean, initial JS
102.3 KB gzipped, six end-to-end tests pass.

Review findings not changed:
- **My pathways counts cards due now, the review box cards due by the end of today.** The plan asks for both.
- **Anyone with the link to an unclaimed pathway can claim it.** The design is "the link is the key".
- **The guide's link check could in theory be fooled by DNS rebinding.** It only reports whether a page answered.

Timing on the rebuilt stack, AI-written pathways, one at a time (seconds):

| Skill | First card | Ready | Steps | Books | Steps without video | Off topic |
|---|---|---|---|---|---|---|
| Public speaking | 6.5 | 14.9 | 7 | 4 | none | step 4 video is background music |
| Video editing | 5.7 | 14.3 | 8 | 4 | none | weak: a graphic design series for titles |
| Sourdough baking | 5.6 | 15.5 | 8 | 3 | none | none |
| UX design | 5.4 | 15.5 | 8 | 4 | 7 | weak: a presentation design career talk |
| Excel for a small business | 5.3 | 14.4 | 8 | 2 | none | step 6 video is Power BI; one book is SQL and Excel |

Median first card 5.6 s (target under 10 s).

README followed in a fresh clone with both keys empty (project `itera-readme`, ports 8090 and 8010, removed
afterwards): Python built, sign-up and one recall worked.

## Next

- Owner STOP. On go: PR `phase4/frontend` into `rebuild`, titled `feat: index-card frontend`.

## Open, for the owner

- Pathways built before a prompt fix keep their old tasks (a nursing one asks for your own vital signs).
- The YouTube search quota (per day) ran out during testing; steps built after that have no video.
- Videos can still be weak: non-English results with English titles ("japanese language class list",
  "AFAAN OROMOOTIIN"), and searches with nothing on the topic (nursing documentation).

## Session B end-to-end run (2026-12-22, real Groq)

A marketing coordinator who knows Excel, 5 hours a week for 26 weeks, "Data analysis", signed out: ready in
12.6 s, "Pathway to Junior Data Analyst", 7 steps. Recall led through sign-up (a short password was refused)
and back to the recall page with the pathway claimed. My pathways showed "0 of 7 recalled"; the theme menu
worked by keyboard; delete removed the row. No sideways scroll at 360 px on any screenshot.

## Session B rulings

- A failed pathway is removed from the device's list when seen. A signed-in learner's My pathways still shows
  it, as "Couldn't be built", so it can be deleted.
- The sample card has no links or boxes, and shows only what the CS50P entry holds (no book).
- In-card links and problem-set boxes keep the 34 px ruled rows, so they are under the 44 px control height;
  a problem-set box takes two rows on touch screens.
- A signed-in non-owner sees their own review box without the switch.
- The review box names the count "Start review (N cards)" from all due cards.

## End-to-end run (2026-12-22, docker compose as project `itera-p4`, real Groq)

"Data analysis", 5 hours a week, 26 weeks, marketing coordinator who knows Excel, signed out:
first card 6.7 s, ready 14.1 s, 7 steps (110 h), 2 books. Sign-up claimed it and cleared the device list.
Python (CS50P): two recalls gave `recalled: 2` and two cards in the 3-day box. No errors in the API log, no
console errors, no sideways scroll at 360 px. JS is served gzipped. The stack and its volumes were removed.

The screenshots came from a throwaway script outside the repo, driving the installed Edge.

## Rulings

- **Made early in Task 2:** a small `authStore` and `useDueCount`, since `api.js` and the top bar need them.
- **A 401 outside sign-in reads "Your sign-in ended. Sign in again."**, not the API's "Could not validate
  credentials". A 502 to 504 with no detail reads "Can't reach Itera".
- **Claiming:** a pathway whose tick import fails stays stored, ticks and all, and is imported at the next
  sign-in, even though the server has already claimed it.
- **The cache is cleared on sign-out from `App.jsx`**, not from inside the store.
- **Building cards have the ruled body** (they are step cards). Try again restores the whole form from
  history; opened from a link, it restores the skill only.
- **ESLint** ignores capitalised unused arguments, so `as: Control` passes.

## Open

- Pathway tabs cut long generated titles short; the full title is on the card and in "All steps".
