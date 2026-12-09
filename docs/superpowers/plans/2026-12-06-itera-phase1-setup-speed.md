# Itera Phase 1: Setup and Speed Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use anthropic-skills:lean-plan-execution with superpowers:executing-plans: do the tasks yourself in this session, one at a time, no implementer subagents. Before the PR, run one realistic end-to-end check (see CLAUDE.md, Working lean). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Itera start reliably with one `docker compose up` on a fresh Windows PC, and make it much lighter and faster by removing ChromaDB/PyTorch.

**Architecture:** Compose moves to the repo root and reads ports and secrets from a root `.env`. A Python bootstrap waits for Postgres, runs migrations and starts uvicorn. Settings load defensively and generate missing secrets. Dependencies are locked with uv. The semantic-relevance layer (ChromaDB + sentence-transformers) is removed; progress checks keep the fuzzy keyword layer and the LLM specificity layer.

**Tech Stack:** FastAPI, SQLAlchemy async, Alembic, Postgres 15, uv, Docker Compose, React 19 + Vite, nginx, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-06-itera-rebuild-design.md` (sections 3, 5.7, 5.9 phase 1)

## Global Constraints

- All phase work merges into the `rebuild` branch (create it from `main` in Task 1). `main` is untouched until phase 4.
- Commits authored by xK3yx; no `Co-Authored-By`, AI trailers or generated-with footers. Conventional commits.
- Ports: `WEB_PORT` default `8080`, `API_PORT` default `8000`. Postgres is not published to the host.
- No `make`, and no manual migration or seed step anywhere in the README.
- The app must start with `GROQ_API_KEY` and `YOUTUBE_API_KEY` both empty.
- Removed: `chromadb`, `sentence-transformers`, `CHROMA_PATH`, the `chroma_data` volume, `/api/v3/admin/reindex-all`.
- Backend image < 400 MB.
- Public docs keep the academic origin generic.

## Review Focus

1. **`.env` saved by Notepad with a UTF-8 BOM and CRLF line endings:** settings must still load, with no `﻿SECRET_KEY` key and no trailing `\r` in values.
2. **Port 8080 or 8000 already in use:** `doctor` must say which port and how to change it, not leave a raw Docker error.
3. **Postgres slower to start than the API on first run:** bootstrap must wait (up to 60 s) rather than crash-loop on the migration.
4. **`SECRET_KEY` still the `change-me` placeholder:** secrets must be generated once and stay stable across restarts (existing JWTs keep working).
5. **No Groq key:** the progress check must accept or reject using the keyword layer alone, not error out.

---

### Task 1: Remove ChromaDB and sentence-transformers

**Files:**
- Delete: `itera-backend/app/services/chroma_service.py`
- Modify: `itera-backend/app/routers/roadmap_progress.py` (enroll indexing ~L60-67; layer 4 ~L139-181)
- Modify: `itera-backend/app/routers/admin.py:26-36` (delete the `reindex-all` route)
- Modify: `itera-backend/app/routers/knowledge_base.py` (drop the `reindex_single_topic` import and call)
- Modify: `itera-backend/app/config.py` (drop `chroma_path`)
- Modify: `itera-backend/requirements.txt` (drop `chromadb`, `sentence-transformers`)
- Test: `itera-backend/tests/test_progress_relevance.py`

**Interfaces:**
- Produces: `relevance_passes(keyword_result: dict) -> tuple[bool, dict]` in `app/routers/roadmap_progress.py` (or a new `app/services/relevance.py`). Returns `(passes, match_details)`; passes when `match_percentage >= 15.0`. `match_details` has keys `keyword_match_percentage`, `keywords_matched`, `keywords_missed`; no `semantic_score`.

- [ ] **Step 1: Create the `rebuild` branch from `main`** and a working branch `phase1/setup-speed` from it.
- [ ] **Step 2: Write failing tests**
  - `test_relevance_passes_on_keyword_match`: `relevance_passes({"match_percentage": 20.0, "matched_keywords": ["for"], "unmatched_keywords": [], ...})[0] is True`
  - `test_relevance_fails_below_threshold`: 10.0 → `False`
  - `test_match_details_has_no_semantic_score`: `"semantic_score" not in details`
  - `test_no_chroma_import`: `importlib.util.find_spec("app.services.chroma_service") is None`
  - `test_reindex_route_gone`: admin `POST /api/v3/admin/reindex-all` → 404 (use the existing admin fixture in `conftest.py`)
- [ ] **Step 3: Run** `cd itera-backend && pytest tests/test_progress_relevance.py -v`. Expected: FAIL.
- [ ] **Step 4: Implement.** Replace the combined score with `relevance_passes`. Delete the enroll-time indexing block. Remove the reindex route and the knowledge-base reindex call. Delete the service file, config field and requirements.
- [ ] **Step 5: Run** `pytest -q`. Expected: all pass. Also run `grep -rn "chroma\|sentence_transformers" itera-backend/app` and expect no output.
- [ ] **Step 6: Commit** `refactor: remove ChromaDB semantic layer from progress checks`

### Task 2: Defensive settings and generated secrets

**Files:**
- Modify: `itera-backend/app/config.py`
- Create: `itera-backend/app/env_files.py`
- Test: `itera-backend/tests/test_settings.py`

**Interfaces:**
- Produces:
  - `read_env_file(path: Path) -> dict[str, str]`: strips a BOM, accepts CRLF, ignores comments/blank lines, strips matching quotes.
  - `ensure_local_secrets(env_local: Path, current: dict[str, str]) -> dict[str, str]`: for `SECRET_KEY` and `JWT_SECRET_KEY`, when missing or starting with `change-me`, writes `secrets.token_urlsafe(48)` into `env_local` once (append; never rewrite an existing value) and returns the merged values.
  - `load_settings() -> Settings`: env vars win over `.env.local`, which wins over `.env`. On a validation error it raises `SystemExit` whose message lists each missing or invalid variable by its env name with one line of what to put there.
  - `get_settings()` stays `lru_cache`'d and calls `load_settings()`.
- Env file locations: repo root `.env` (resolve as `Path(__file__).parents[2]`) for running outside Docker. Generated secrets go to `$ITERA_STATE_DIR/secrets.env` (default `<repo>/.itera-state/`; in Docker `/app/state` on the named volume `api_state`). Precedence: env vars > `secrets.env` > `.env`. Use `secrets.env` wherever this task says `.env.local`.

- [ ] **Step 1: Write failing tests** (use `tmp_path`)
  - `test_bom_crlf_env_parsed`: a file written as `b"\xef\xbb\xbfSECRET_KEY=abc\r\nDEBUG=false\r\n"` → `{"SECRET_KEY": "abc", "DEBUG": "false"}`
  - `test_quotes_stripped`: `GROQ_API_KEY="gsk_1"` → `gsk_1`
  - `test_placeholder_secret_replaced_once`: the first call writes a 64-char value; a second call returns the same value and the file still has exactly one `SECRET_KEY=` line
  - `test_real_secret_kept`: `SECRET_KEY=mine` is unchanged and nothing is written
  - `test_missing_database_url_message`: `load_settings()` with no `DATABASE_URL` raises `SystemExit` whose text contains `DATABASE_URL`
  - `test_starts_without_llm_or_youtube_keys`: settings load with both empty; `llm_provider_order == ["ollama"]`
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** per the Interfaces block. Keep every existing field except `chroma_path`. Change the `cors_origins` default to `http://localhost:8080,http://localhost:5173`.
- [ ] **Step 4: Run** `pytest -q`. Expected: pass.
- [ ] **Step 5: Commit** `fix: tolerate BOM/CRLF env files and generate placeholder secrets`

### Task 3: Bootstrap: wait for the database, migrate, serve

**Files:**
- Create: `itera-backend/app/bootstrap.py`
- Modify: `itera-backend/Dockerfile` (CMD)
- Test: `itera-backend/tests/test_bootstrap.py`

**Interfaces:**
- Produces:
  - `async wait_for_db(url: str, timeout_s: float = 60, interval_s: float = 1) -> None`: retries `SELECT 1`; raises `SystemExit("Database not reachable at <host>:<port> after 60s ...")` on timeout. Never prints the password.
  - `run_migrations() -> None`: Alembic `command.upgrade(cfg, "head")` in-process.
  - `main() -> None`: wait → migrate → `uvicorn.run("app.main:app", host="0.0.0.0", port=8000)`.
  - The Dockerfile CMD becomes `["python", "-m", "app.bootstrap"]`.

- [ ] **Step 1: Write failing tests**
  - `test_wait_for_db_succeeds_after_retries`: patch the connect to fail twice and then succeed; returns within `3 * interval_s`
  - `test_wait_for_db_times_out_without_password`: always fails, `timeout_s=0.2` → `SystemExit`; the message omits the password from `postgresql+asyncpg://u:secretpw@db:5432/x`
  - `test_main_order`: patch the three steps; the call order is wait, migrate, serve
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `pytest -q`. Expected: pass.
- [ ] **Step 5: Commit** `feat: bootstrap waits for Postgres and runs migrations on start`

### Task 4: Root compose, ports from env, dev compose

**Files:**
- Create: `docker-compose.yml` (root), `docker-compose.dev.yml`, `.env.example` (root), `.gitattributes`, `itera-backend/.dockerignore`, `itera-frontend/.dockerignore`
- Delete: `itera-backend/docker-compose.yml`, `itera-backend/.env.example`
- Modify: `itera-frontend/nginx.conf` (proxy timeouts 600 → 120), `.gitignore` (add `.itera-state/`, drop `chroma_data/`)
- Test: `itera-backend/tests/test_compose_config.py`

**Interfaces:**
- Compose services:
  - `db`: postgres:15-alpine, healthcheck, no `ports`
  - `api`: build `./itera-backend`, `env_file: .env`, `ports: ["${API_PORT:-8000}:8000"]`, `DATABASE_URL` built from the `POSTGRES_*` values, depends on healthy `db`, `ITERA_STATE_DIR=/app/state`, named volume `api_state:/app/state` so generated secrets persist across restarts (never bind-mount a single file: on Windows a missing file becomes a directory)
  - `web`: build `./itera-frontend`, `ports: ["${WEB_PORT:-8080}:80"]`
- `docker-compose.dev.yml` override: api runs `uvicorn --reload` with `./itera-backend/app` mounted; web runs `npm run dev -- --host` on 5173 with the source mounted and the Vite proxy pointing `/api` at `http://api:8000`.
- `.env.example` (root): every variable with a one-line comment. Secrets left as `change-me` and a note that they are generated on first start. `WEB_PORT`/`API_PORT` included.
- `.gitattributes`: `* text=auto`, `*.sh text eol=lf`, `*.ps1 text eol=crlf`.
- `.dockerignore`s exclude `node_modules`, `dist`, `.env*`, `__pycache__`, `.venv`.

- [ ] **Step 1: Write failing test** `test_compose_config.py` (parse with PyYAML, skip when the file is absent):
  - `db` has no `ports`
  - `web.ports[0] == "${WEB_PORT:-8080}:80"`
  - `api.ports[0] == "${API_PORT:-8000}:8000"`
  - there is no `chroma_data` volume
  - `api_state` is a named volume mounted at `/app/state`
  - `itera-backend/docker-compose.yml` does not exist
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Write the files.** Run `docker compose config` with a copy of `.env.example` as `.env`. Expected: it renders with no warnings.
- [ ] **Step 4: Run** `pytest -q`. Expected: pass.
- [ ] **Step 5: Commit** `fix: move compose to repo root with configurable ports`

### Task 5: Locked dependencies with uv

**Files:**
- Create: `itera-backend/pyproject.toml`, `itera-backend/uv.lock`
- Delete: `itera-backend/requirements.txt`
- Modify: `itera-backend/Dockerfile`, `.github/workflows/ci.yml` (backend job)

**Interfaces:**
- `pyproject.toml`:
  - runtime deps: the current requirements minus Chroma/sentence-transformers and minus the test tools. `openai` pinned to the version uv resolves today (`==`), `pyyaml` added.
  - `[dependency-groups] dev = pytest, pytest-asyncio, aiosqlite, anyio[trio]`
  - `requires-python = ">=3.12,<3.13"`
- Dockerfile:
  - `FROM python:3.12-slim`
  - copy uv from `ghcr.io/astral-sh/uv`
  - `uv sync --frozen --no-dev` before copying the app
  - `CMD ["python","-m","app.bootstrap"]` with `PATH` including `/app/.venv/bin`
- CI backend: `astral-sh/setup-uv`, then `uv sync --frozen`, then `uv run pytest -q`.

- [ ] **Step 1:** `uv lock`, then `uv sync`, then `uv run pytest -q`. Expected: all pass.
- [ ] **Step 2:** `docker build -t itera-api itera-backend && docker image inspect itera-api --format '{{.Size}}'`. Expected: < 400000000. (If the cloud proxy blocks the image build, record that and verify the size in Task 9 instead.)
- [ ] **Step 3: Commit** `chore: lock backend dependencies with uv and drop ML packages`

### Task 6: Doctor scripts and README setup

**Files:**
- Create: `scripts/doctor.ps1`, `scripts/doctor.sh`
- Modify: `README.md` (setup section only)

**Interfaces:**
- Both scripts check, in order, printing `OK`/`FIX` lines with a plain-English fix for each `FIX`:
  1. Docker installed and the daemon running
  2. `.env` exists (else copy it from `.env.example`)
  3. `WEB_PORT`/`API_PORT` free, or already used by Itera's own containers
  4. `docker compose ps` state
  5. `GET http://localhost:$API_PORT/health` returns 200
  6. `GROQ_API_KEY`/`YOUTUBE_API_KEY` empty, which is a `NOTE` about what's limited, not an error
- Exit code 0 when there's no `FIX`.
- README setup = three steps: copy `.env.example` to `.env` (optionally add a Groq key), `docker compose up --build`, open `http://localhost:8080`. Then "If something fails: run `scripts\doctor.ps1` (Windows) or `scripts/doctor.sh`."

- [ ] **Step 1:** `/health` already exists in `app/main.py` and returns `{"status": "healthy", ...}`. The scripts check for HTTP 200 only.
- [ ] **Step 2:** Write both scripts. Run `bash scripts/doctor.sh` with the stack down. Expected: a `FIX` line for compose state and exit code ≠ 0. Run `shellcheck scripts/doctor.sh` if available. Expected: clean.
- [ ] **Step 3:** Update the README.
- [ ] **Step 4: Commit** `docs: one-command setup and doctor scripts`

### Task 7: Benchmark script

**Files:**
- Create: `itera-backend/scripts/bench.py`

**Interfaces:**
- `python scripts/bench.py --base http://localhost:8000` registers a throwaway user and prints a table of p50/p95 over 5 runs for:
  - `POST /api/v1/auth/login`
  - `GET /api/v3/roadmaps/`
  - a progress log on a seeded topic. When no LLM is configured this measures the keyword path; target < 300 ms.
- It deletes the throwaway user at the end through the admin API when `ADMIN_EMAILS` includes it; otherwise it prints a note.

- [ ] **Step 1:** Write it. Run it against the running stack. Record the numbers in the PR description (before = 38 s progress check from the earlier audit).
- [ ] **Step 2: Commit** `chore: add API benchmark script`

### Task 8: CI builds the images

**Files:**
- Modify: `.github/workflows/ci.yml`

- [ ] **Step 1:** Add a `docker` job:
  - `docker compose build`
  - assert the api image is < 400 MB
  - `docker compose up -d`
  - poll `http://localhost:8000/health` for 120 s
  - `curl -f http://localhost:8080/`
  - `docker compose down -v`
  - It uses a CI `.env` copied from `.env.example`.
- [ ] **Step 2:** Push the branch and confirm all CI jobs are green (`gh run watch`).
- [ ] **Step 3: Commit** `ci: build and smoke-test the compose stack`

### Task 9: Windows fresh-clone acceptance and PR

- [ ] **Step 1:** On the owner's Windows laptop, in a new folder:
  - `git clone` the branch
  - `copy .env.example .env`
  - `docker compose up --build`
  - Expected: the API logs show migrations ran; `http://localhost:8080` loads; register, generate a roadmap (with the owner's Groq key), log progress.
  - Then run `scripts\doctor.ps1`. Expected: all `OK`, exit code 0.
- [ ] **Step 2:** Record the image size and the cold start time (target < 3 min) in the PR description.
- [ ] **Step 3:** Open a PR `phase1/setup-speed` → `rebuild`, titled `fix: one-command setup, lighter backend`, with the bench numbers. **Owner sign-off** on the Windows run before merge.
