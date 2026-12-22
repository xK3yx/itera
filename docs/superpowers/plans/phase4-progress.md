# Phase 4 progress

Branch `phase4/frontend` (from `rebuild` at `532a5ce`). Updated 2026-12-22, end of session E4. The owner approved the look and sessions B2, C and E1. No PR.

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

## Session E3 (2026-12-22): fixes from the owner's test

| Fix | Commit |
|---|---|
| a. A guide table shows as stacked rows; no angle brackets on links; the prompt forbids tables | `94f070c` |
| b. A video or book that names only other languages than the learner's is dropped | `0b05c7c` |
| c. The model chooses each step's video, or none | `9675edd` |
| d. The outline prompt asks for the core topics | `9d087ab` |
| e. A practice site no longer hides the hands-on task | `50f53c4` |
| f. A listed key point needs most of its items (**prompt only; fails on the real example**) | `5039e7e` |
| g. A first Partly or Missed "Goes in the 1-day box" | `e0343a3` |
| h. My pathways counts cards due by the end of the day | `ce749b2` |

550 backend tests pass (with `TEST_POSTGRES_URL`, none skipped), 272 frontend, lint and build clean, initial
JS 102.3 KB gzipped, six end-to-end tests pass (on 20b).

**Model used for the checks.** The key's limit for `openai/gpt-oss-120b` (100 requests a day) ran out after
three calls, so the checks below ran on `openai/gpt-oss-20b`, set for the test run only. Nothing from checks 3,
4 and 5 is verified on the configured model.

### Check 2: video choice on cached results (20b)

| Step | Old video | New video |
|---|---|---|
| Public speaking 1 | Public Speaking 101 | same |
| 2 | Develop Communication... (playlist) | Learn Public Speaking |
| 3 | Learn Public Speaking | Public Speaking 101 |
| 4 | Presentation Background Music | Public Speaking 101 |
| 5 | Master the Art of Public Speaking (Simerjeet Singh) | same |
| 6 | Self-paced course: public speaking anxiety | same |
| 7 | Public speaking | What to say - speaking skills practice |
| Excel 1 | Excel for Business & Finance | MS-Excel |
| 2 | MS-Excel | same |
| 3 | Microsoft Excel Tutorial Videos | same |
| 4 | Excel Full Course 2025 | Automated Inventory System in Excel |
| 5 | Financial Modeling step by step | Excel for Finance and Accounting |
| 6 | Financial Reporting with Power BI | Excel Full Course 2025 |
| 7 | Excel VBA Macro Automation | same |
| 8 | FREE Excel Course | none |
| UX 1 | Foundations of UX Design by Google | same |
| 2 | User Research Methods | UX Research & User-Centered Design |
| 3 to 6 | IA, Interaction Design, Low Fidelity Prototype, Usability Testing | same |
| 7 | none | none (no cached results) |
| 8 | Presentation Design as a Career | Make A Professional Graphic Design Portfolio |
| DSA 1 | MIT 6.0002 (data science) | **same, still wrong** |
| 2 | Big O Notation | same |
| 3 | Data Structures and Algorithms (Bro Code) | DSA with Python |
| 4 | Complete C++ DSA Course | none |
| 5 | Sorting in data structure | Sorting Algorithms |
| 6 | Data Structure & Algorithms Course | same |
| 7 | Complete Tree Data Structure Course | Tree Data Structure |
| 8 | Graph (GeeksforGeeks) | same |

One tuning round for DSA step 1 did not change the pick, so it was not kept.

### Check 3: outlines without videos (20b)

- **Data structures and algorithms** (56 of 64 h): Arrays and Linked Lists; Stacks, Queues, and Deques; **Hash
  Tables and Dictionaries (step 3)**; Trees and Binary Search Trees; Sorting Algorithms; Graph Representation
  and Traversal. No step for searching or recursion.
- **Portrait photography:** Fundamentals of Light; Camera Settings Basics; Composition & Framing; Lens Choice &
  Focal Length; Post-Processing Basics; Portrait Session Planning.
- **Bookkeeping:** Fundamentals of Accounting; Chart of Accounts & Account Types; Recording Transactions; Bank
  Reconciliation; Financial Statements Preparation; Internal Controls & Closing Process.

### Checks 4 and 5 (20b)

- Guide, asked twice: no tables, pipes or angle brackets, no sideways scroll on desktop or phone. Screenshots:
  `Desktop\itera-phase4\session-e3`.
- Recall example (O(n) and O(n^2) only): the complexity-classes point came back **covered**. A clearer counting
  rule did not change it, so it was not kept.
- Public speaking, one build: first card 7.4 s, ready 14.3 s, 8 video choices all answered (0.3 to 0.7 s),
  step 7 without a video.

## Session E4 (2026-12-22): AI requests and the last fixes

| Fix | Commit |
|---|---|
| a. One video choice per pathway; the course match is part of the outline request | `3898518` |
| b. `GROQ_FALLBACK_MODEL` at a daily limit; one message when both are used up | `0dd6934` |
| c. The code counts a listed key point's items and names the missing ones | `c450e4f` |
| d. Guide: at most 150 words, plain maths; LaTeX markers are dropped outside code | `497641b` |

565 backend tests pass (with `TEST_POSTGRES_URL`, none skipped), 274 frontend, lint and build clean, initial
JS 102.3 KB gzipped, six end-to-end tests pass.

How fix a works, beyond the brief:

- Three requests in total needed the matcher's own request gone. When no rule matches a skill, the outline
  request lists the courses and may answer with a `course_id` instead of a plan. `llm_choose_course` is removed.
- The outline now runs at temperature 0, because it also matches.
- Cards are shown without videos; the page reads them when it refetches at "done". The choice waits up to 30 s.

### Real run (rebuilt `itera-p4`, data kept)

The main model was almost out of its daily limit before the run. **10 real requests**: 7 answered, 3 refused
for the daily limit and answered by `gpt-oss-20b` at once. Books came from the cache.

Data structures and algorithms (knows basic Python, 8 h x 8 weeks): first card **6.2 s**, ready **13.6 s**,
64 h, 3 requests (outline on 120b; video choice refused there, then 20b).

| Step | Video (channel) |
|---|---|
| 1 Complexity Foundations | Data Structure & Algorithms Course (2026) (Jenny's Lectures) |
| 2 Arrays and Lists | Array Data Structure (GeeksforGeeks) |
| 3 Stacks and Queues | Stacks, Chapter 6 (Neso Academy) |
| 4 Linked Lists | Singly Linked List (Neso Academy) |
| 5 Recursion and Divide-and-Conquer | divide and conquer (Garv Manchanda) |
| 6 Binary Trees and BSTs | Complete Tree Data Structure Course for Interviews (Kunal Kushwaha) |
| 7 Heaps and Priority Queues | 2.6.3 Heap, Heap Sort (Abdul Bari) |
| 8 Graph Basics and Traversals | Graphs (Shradha Khapra) |

- Recall case (only O(n) and O(n^2) given), on 20b: **missed**, "Still to recall: O(1), O(log n), O(n log n)."
- Guide, "Explain Big-O Notation Fundamentals with a simpler example", step 1 open, on 120b: 145 words of prose
  (163 with the code), no LaTeX. No step has that title.
- Daily limit, simulated (fake Groq inside the api container, real app and database): the build, the guide and
  the feedback gave the message; CS50P built and recall saved with no request.
- Screenshots and a throwaway account: `Desktop\itera-phase4\session-e4`.

## Next

- Owner STOP. On go: PR `phase4/frontend` into `rebuild`, titled `feat: index-card frontend`.

## Open, for the owner

- **This DSA outline has no hash table step and no sorting step** (E3's outline on 20b had both).
- **Step 1's video is a general DSA course**, not one on complexity.
- **A skill no rule matches needs the model even when a course covers it** ("Learning Chinese"), so it fails
  while the limit is used up, although the message says course pathways still work.
- **Videos are filtered by language, not searched by it**, so a step can end up with none. SQL counts as a
  language: "I know SQL" drops a video that names only Python.
- Pathways built before a prompt fix keep their old tasks (a nursing one asks for your own vital signs).
- The YouTube search quota (per day) ran out in earlier testing; steps built after that have no video.
- Videos can still be weak: non-English results with English titles, and searches with nothing on the topic.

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
