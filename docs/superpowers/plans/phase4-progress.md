# Phase 4 progress

Branch `phase4/frontend` (from `rebuild` at `532a5ce`). Updated 2026-12-22, end of session A. No PR.

## Done

| Task | Commit | Tests after |
|---|---|---|
| 1 Review box counts, pathway totals, 30-day sign-in, nginx gzip | `2d8e55a` | 448 backend (with `TEST_POSTGRES_URL`) |
| 2 Foundation: tokens, API and SSE clients, theme, shell | `0dac981` | 89 frontend |
| 3 Sign-in and claiming | `60eff5e` | 100 frontend |
| 4 Start page and live building | `7099e58` | 114 frontend |

Lint and build are clean. Initial JS is 91.5 KB gzipped.

## Next: session B (Tasks 5 and 6, then the owner STOP)

- `features/pathway/PathwayPage.jsx` exists with loading, not-found, error and building states. Task 5
  replaces the placeholder at the bottom of it. `/p/:pid/*` routes to it.
- `hooks/useProgress.js` has `useDueCount` only. `lib/dates.js`, `lib/storage.js`, `ui/*` are ready.
- `useBuildStream` already writes late books into the `['pathway', pid]` cache.
- `tests/fakeApi.js` and `tests/render.jsx` (`renderApp(path)`) are the test harness.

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

- The local `.env` still has `JWT_EXPIRE_MINUTES=1440`, which overrides the new 30-day default.
- A failed pathway stays in the device's list, so "Carry on" can point at it.
- Pathways, Journal and Review box are placeholders until sessions B and C.
