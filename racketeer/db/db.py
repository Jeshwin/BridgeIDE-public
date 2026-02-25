"""Racketeer database — asyncpg connection pool and project queries."""

import json

import asyncpg
import aiohttp.web as web


async def init_db(app: web.Application) -> None:
    """Create asyncpg pool with JSONB codec and attach to app."""
    db_url = app["settings"].database_url
    dsn = db_url.replace("postgresql+asyncpg://", "postgresql://")

    async def _init_conn(conn):
        await conn.set_type_codec(
            "jsonb",
            encoder=json.dumps,
            decoder=json.loads,
            schema="pg_catalog",
        )

    app["db"] = await asyncpg.create_pool(dsn, min_size=2, max_size=10, init=_init_conn)


async def close_db(app: web.Application) -> None:
    if app.get("db"):
        await app["db"].close()


async def get_project_by_slug(pool: asyncpg.Pool, slug: str) -> dict | None:
    """Fetch a project row by slug, or None if not found."""
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT id, name, slug, container_name, working_dir, docker_image, status
            FROM projects
            WHERE slug = $1
            """,
            slug,
        )
    if not row:
        return None
    return {
        "id": str(row["id"]),
        "name": row["name"],
        "slug": row["slug"],
        "container_name": row["container_name"],
        "working_dir": row["working_dir"] or "/workspace",
        "docker_image": row["docker_image"],
        "status": row["status"],
    }
