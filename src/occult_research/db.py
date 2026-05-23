from contextlib import asynccontextmanager
from typing import AsyncIterator

from surrealdb import AsyncSurreal

from occult_research.config import Settings, get_settings


@asynccontextmanager
async def connect(settings: Settings | None = None) -> AsyncIterator[AsyncSurreal]:
    """Open an authenticated SurrealDB session scoped to the configured namespace + database."""
    cfg = settings or get_settings()
    db = AsyncSurreal(cfg.surreal_url)
    try:
        await db.signin(
            {
                "username": cfg.surreal_user,
                "password": cfg.surreal_pass,
                "namespace": cfg.surreal_namespace,
                "database": cfg.surreal_database,
            }
        )
        await db.use(cfg.surreal_namespace, cfg.surreal_database)
        yield db
    finally:
        # The HTTP connection class doesn't implement close() (only the WS one does).
        try:
            await db.close()
        except NotImplementedError:
            pass
