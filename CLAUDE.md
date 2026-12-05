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

- Executing a plan in `docs/superpowers/plans/`: `superpowers:subagent-driven-development`.
- Any feature or bug fix: `superpowers:test-driven-development` (failing test first).
- Any unexpected failure or bug: `superpowers:systematic-debugging` before changing code.
- Before saying work is done, committing or opening a PR: `superpowers:verification-before-completion`.
- Any frontend or visual work: `impeccable` (read `PRODUCT.md`; follow its new-work and finish-review flow). For React performance: `vercel:react-best-practices`.
- New features or design changes not yet in a spec: `superpowers:brainstorming` first.

The design lives in `docs/superpowers/specs/2026-12-06-itera-rebuild-design.md`, plans in `docs/superpowers/plans/`, and the chosen visual direction in `docs/design/itera-mockups/` (board `Cards.dc.html`). Read the relevant one before starting.

Plans with an **Owner STOP** step: stop there and wait for the owner's approval before continuing.
