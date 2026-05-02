"""Racketeer database — asyncpg connection pool and project queries."""

import json
import logging

import asyncpg
import aiohttp.web as web

logger = logging.getLogger(__name__)

# Module-level pool for lifecycle background tasks (separate from app-scoped pool)
_lifecycle_pool: asyncpg.Pool | None = None


async def init_lifecycle_pool(database_url: str) -> None:
    """Create asyncpg pool for lifecycle background tasks."""
    global _lifecycle_pool
    dsn = database_url.replace("postgresql+asyncpg://", "postgresql://")
    _lifecycle_pool = await asyncpg.create_pool(dsn, min_size=2, max_size=10)
    logger.info("Lifecycle DB pool initialized")


async def close_lifecycle_pool() -> None:
    """Close the lifecycle asyncpg pool."""
    global _lifecycle_pool
    if _lifecycle_pool:
        await _lifecycle_pool.close()
        _lifecycle_pool = None
        logger.info("Lifecycle DB pool closed")


async def get_project_by_slug_lifecycle(slug: str) -> dict | None:
    """
    Fetch a project row by slug for lifecycle operations.

    Returns container_name, working_dir, docker_image, course_id,
    assignment_id, and read_only, or None if not found.
    """
    async with _lifecycle_pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT slug, container_name, working_dir, docker_image,
                   course_id, assignment_id,
                   COALESCE(read_only, false) AS read_only
            FROM projects
            WHERE slug = $1
            """,
            slug,
        )
    if not row:
        return None
    return {
        "slug": row["slug"],
        "container_name": row["container_name"],
        "working_dir": row["working_dir"] or "/workspace",
        "docker_image": row["docker_image"],
        "course_id": row["course_id"],
        "assignment_id": row["assignment_id"],
        "read_only": row["read_only"],
    }


async def set_project_read_only(slug: str, read_only: bool) -> None:
    """Set the read_only flag on a project."""
    async with _lifecycle_pool.acquire() as conn:
        await conn.execute(
            "UPDATE projects SET read_only = $1 WHERE slug = $2",
            read_only,
            slug,
        )


async def get_active_projects_with_assignments() -> list[dict]:
    """Return all active projects that have an assignment_id set."""
    async with _lifecycle_pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT p.slug, p.container_name, p.course_id, p.assignment_id
            FROM projects p
            WHERE p.status != 'stopped'
              AND p.assignment_id IS NOT NULL
              AND p.course_id IS NOT NULL
            """,
        )
    return [dict(row) for row in rows]


async def get_instructor_canvas_token(course_id: str) -> str | None:
    """Fetch the canvas_access_token for an instructor user."""
    async with _lifecycle_pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT canvas_refresh_token
            FROM users
            WHERE is_teacher = true
            LIMIT 1
            """,
        )
    if not row:
        return None
    # canvas_refresh_token stores the access token in our schema
    return row["canvas_refresh_token"]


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


async def get_user_is_teacher(pool: asyncpg.Pool, user_id: str) -> bool:
    """Return True if the user has instructor status."""
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT is_teacher FROM users WHERE id = $1", user_id
        )
    return bool(row and row["is_teacher"])


async def get_project_by_slug(pool: asyncpg.Pool, slug: str) -> dict | None:
    """Fetch a project row by slug, or None if not found."""
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT id, name, slug, container_name, working_dir, docker_image,
                   status, course_id, assignment_id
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
        "course_id": row["course_id"],
        "assignment_id": row["assignment_id"],
    }
