"""Container entrypoint: wait for Postgres, run migrations, load the catalogue, serve."""
import asyncio
import logging
import time
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import get_settings

logger = logging.getLogger("itera.bootstrap")
_BACKEND_ROOT = Path(__file__).resolve().parents[1]


async def _try_connect(url: str) -> None:
    engine = create_async_engine(url, pool_pre_ping=False)
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    finally:
        await engine.dispose()


async def wait_for_db(url: str, timeout_s: float = 60, interval_s: float = 1) -> None:
    """Retry SELECT 1 until it works. Exits with a password-free message on timeout."""
    deadline = time.monotonic() + timeout_s
    attempt = 0
    while True:
        attempt += 1
        try:
            await _try_connect(url)
            return
        except Exception as e:  # noqa: BLE001 - any failure means "not ready yet"
            if time.monotonic() + interval_s > deadline:
                parsed = make_url(url)
                raise SystemExit(
                    f"Database not reachable at {parsed.host}:{parsed.port} after {timeout_s:g}s "
                    f"({type(e).__name__}). Check that the db container is running "
                    "(`docker compose ps`) and that POSTGRES_* in .env match."
                ) from None
            if attempt == 1:
                logger.info("Waiting for the database...")
            await asyncio.sleep(interval_s)


def run_migrations() -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config()  # no ini file: keeps alembic from reconfiguring app logging
    cfg.set_main_option("script_location", str(_BACKEND_ROOT / "alembic"))
    command.upgrade(cfg, "head")


async def _sync_catalogue(url: str) -> None:
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.catalogue.schema import CatalogueError
    from app.catalogue.sync import sync_catalogue

    # A throwaway engine: the app's pool must not be tied to this short-lived event loop.
    engine = create_async_engine(url)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as db:
            await sync_catalogue(db)
    except CatalogueError as e:
        raise SystemExit(f"Itera cannot start: {e}") from None
    finally:
        await engine.dispose()


def _sync() -> None:
    asyncio.run(_sync_catalogue(get_settings().database_url))


def _wait() -> None:
    asyncio.run(wait_for_db(get_settings().database_url))


def _serve() -> None:
    import uvicorn

    # proxy_headers off: the visitor's address is read in app.client_address, by PROXY_HOPS.
    uvicorn.run("app.main:app", host="0.0.0.0", port=get_settings().port, proxy_headers=False)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    _wait()
    run_migrations()
    _sync()
    _serve()


if __name__ == "__main__":
    main()
