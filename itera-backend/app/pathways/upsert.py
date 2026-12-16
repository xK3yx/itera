"""Insert-or-update in one statement, so two builds writing the same key don't collide."""
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession


async def upsert(db: AsyncSession, model, rows: list[dict], key: str) -> None:
    dialect = sqlite if db.get_bind().dialect.name == "sqlite" else postgresql
    insert = dialect.insert(model).values(rows)
    await db.execute(insert.on_conflict_do_update(
        index_elements=[key],
        set_={name: insert.excluded[name] for name in rows[0] if name != key},
    ))
