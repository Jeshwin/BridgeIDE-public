"""Cerberus database — asyncpg connection pool and project queries."""

import asyncpg

_pool: asyncpg.Pool | None = None


async def init_pool(database_url: str) -> None:
    """Create asyncpg pool and set as module-level pool."""
    global _pool
    dsn = database_url.replace("postgresql+asyncpg://", "postgresql://")
    _pool = await asyncpg.create_pool(dsn, min_size=2, max_size=10)


async def close_pool() -> None:
    """Close the asyncpg pool."""
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


async def get_project_by_slug(slug: str) -> dict | None:
    """
    Fetch a project row by slug.

    Returns a dict with container_name, working_dir, docker_image,
    course_id, assignment_id, and read_only, or None if not found.
    """
    async with _pool.acquire() as conn:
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
    async with _pool.acquire() as conn:
        await conn.execute(
            "UPDATE projects SET read_only = $1 WHERE slug = $2",
            read_only,
            slug,
        )


async def get_active_projects() -> list[dict]:
    """
    Return all projects where status != 'stopped',
    with course_id and assignment_id not null.
    """
    async with _pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT slug, container_name, course_id, assignment_id,
                   COALESCE(read_only, false) AS read_only
            FROM projects
            WHERE status != 'stopped'
              AND course_id IS NOT NULL
              AND assignment_id IS NOT NULL
            """,
        )
    return [dict(row) for row in rows]


async def get_active_projects_with_assignments() -> list[dict]:
    """
    Return all projects where status != 'stopped' and assignment_id is not null.
    """
    async with _pool.acquire() as conn:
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
    """
    Fetch the canvas_access_token for an instructor user.

    Simplified — in production this would filter by course enrollment.
    """
    async with _pool.acquire() as conn:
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
