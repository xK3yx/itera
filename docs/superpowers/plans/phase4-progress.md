# Phase 4 progress

Branch `phase4/frontend` (from `rebuild` at `532a5ce`). Updated 2026-12-22, end of session B, **at the Owner STOP**. No PR.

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

## Next: the owner reviews the look, then one round of changes, then session C (Tasks 7 and 8)

- Recall and print have their routes (`/p/:pid/step/:n/recall`, `/p/:pid/print`) with placeholders.
- `features/pathway/StepCard.jsx` exports `CardFace` (no ticks: read-only, used by the start page sample).
- `hooks/useProgress.js` has `useReview`, `useReviewSwitch` and `useTicks`. Query keys under `['review']`
  are invalidated together.
- `tests/device.js` can set the screen width (`device.setWidth(360)`); layouts that differ in content use
  `lib/media.js`.
- Screenshots: `Desktop\itera-phase4\session-b`. The stack runs as compose project `itera-p4`.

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

## Found, not fixed

- The API has no `pool_pre_ping`: after the database restarts, the first request on each pooled connection
  answers 500. Seen once when compose recreated the database under a running API.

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
- Journal and Review box are placeholders until session C.
