# Repository conventions

Notes for any Claude Code session (or other contributor) working in this repo.

## Authorship

- All commits are authored by **xK3yx**.
- **Do not** add `Co-Authored-By:` trailers, AI attribution lines, or generated-with footers to commit messages.
- Local git config:
  - `user.name = xK3yx`
  - `user.email = 58119332+xK3yx@users.noreply.github.com`

## Commit messages

Plain conventional commits: `feat:`, `fix:`, `docs:`, `chore:`, `refactor:`, `test:`. Short subject, optional body explaining the *why*. No footers other than `BREAKING CHANGE:` when applicable.

## Branches

The rebuild runs on the `rebuild` integration branch. Each phase is a branch off `rebuild` (`phase1/setup-speed`, `phase2/pathway-engine`, ...) with a PR back into `rebuild`. `main` stays on the working app until phase 4 is accepted.

## Skills to use

When these skills are installed, use them without being asked:

- Executing a plan in `docs/superpowers/plans/`: `anthropic-skills:lean-plan-execution` with `superpowers:executing-plans` (do the tasks yourself in the session; no implementer subagents).
- Any feature or bug fix: `superpowers:test-driven-development` (failing test first).
- Any unexpected failure or bug: `superpowers:systematic-debugging` before changing code.
- Before saying work is done, committing or opening a PR: `superpowers:verification-before-completion`.
- Any frontend or visual work: `impeccable` (read `PRODUCT.md`; follow its new-work and finish-review flow). For React performance: `vercel:react-best-practices`.
- New features or design changes not yet in a spec: `superpowers:brainstorming` first.

The design lives in `docs/superpowers/specs/2026-12-06-itera-rebuild-design.md`, plans in `docs/superpowers/plans/`, and the chosen visual direction in `docs/design/itera-mockups/` (board `Cards.dc.html`). Read the relevant one before starting.

Plans with an **Owner STOP** step: stop there and wait for the owner's approval before continuing.

## Working lean

Lessons from the Echelon rebuild, which cost far more tokens than it needed to:

- **No implementer subagents.** Do plan tasks yourself in the main session, one at a time. A subagent only for the final whole-branch review, on Sonnet.
- **One phase per session.** Start a fresh session for each phase and after each merged PR. Do not run into context compaction.
- **Start from merged ground.** The spec and plan must be on the branch you build from. If they only live on an unmerged docs branch, stop and ask the owner to merge it.
- **Check spec facts against the data** (ids, codes, versions, thresholds) before relying on them, and report any that are wrong.
- **Gates test outcomes.** If a gate fails, one fix or tuning round at most, then stop with a before/after table. Never widen a pass rule without the owner's approval.
- **One realistic end-to-end run before every PR**, using a realistic learner goal (for example a career switcher who wants to become a data analyst in 6 months with 5 hours a week), through the real pipeline (and the real model when a key is in `.env`). Report what a user would see.
- **AI steps are repeatable and sane.** LLM calls that extract, classify or match use temperature 0, leave enough token budget for reasoning models, and their output is sanity-checked (identical answers for different inputs is a failure).
- **Clean up before reporting:** no background tasks still running, no temporary files left in the repo.
