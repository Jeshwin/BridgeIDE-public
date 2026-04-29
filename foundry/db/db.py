"""Foundry database — asyncpg connection pool and environment queries."""

import json

import asyncpg
from aiohttp import web


async def init_db(app: web.Application) -> None:
    """Create asyncpg pool with JSONB codec and attach to app."""
    db_url = app["config"].foundry_database_url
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
    await app["db"].close()


async def create_environment(pool: asyncpg.Pool, owner_id: str, data: dict) -> dict:
    """Insert a new environment row and return it as a dict."""
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO environments
                (name, owner_id, language, language_version,
                 packages, file_structure, scripts)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            RETURNING id, name, owner_id, language, language_version,
                      packages, file_structure, scripts,
                      docker_image, build_status,
                      created_at, updated_at
            """,
            data["name"],
            owner_id,
            data["language"],
            data["language_version"],
            data.get("packages", []),
            data.get("file_structure", []),
            data.get("scripts", {}),
        )
    return _row_to_dict(row)


async def get_environment(pool: asyncpg.Pool, environment_id: str) -> dict | None:
    """Fetch a single environment by id, or None if not found."""
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT id, name, owner_id, language, language_version,
                   packages, file_structure, scripts,
                   docker_image, build_status,
                   created_at, updated_at
            FROM environments
            WHERE id = $1
            """,
            environment_id,
        )
    return _row_to_dict(row) if row else None


async def list_environments(pool: asyncpg.Pool, owner_id: str) -> list[dict]:
    """Return all environments for a given owner, newest first."""
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT id, name, owner_id, language, language_version,
                   packages, file_structure, scripts,
                   docker_image, build_status,
                   created_at, updated_at
            FROM environments
            WHERE owner_id = $1
            ORDER BY created_at DESC
            """,
            owner_id,
        )
    return [_row_to_dict(r) for r in rows]


async def get_environment_by_project_slug(pool: asyncpg.Pool, slug: str) -> dict | None:
    """Return the environment linked to a project (by slug), or None."""
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT e.id, e.name, e.language, e.language_version,
                   e.scripts, e.file_structure
            FROM environments e
            JOIN projects p ON p.environment_id = e.id
            WHERE p.slug = $1
            """,
            slug,
        )
    if not row:
        return None
    return {
        "id": str(row["id"]),
        "name": row["name"],
        "language": row["language"],
        "language_version": row["language_version"],
        "scripts": row["scripts"],
        "file_structure": row["file_structure"],
    }


async def update_environment_build_status(
    pool: asyncpg.Pool,
    environment_id: str,
    build_status: str,
    docker_image: str | None = None,
) -> None:
    """Update build_status (and optionally docker_image) for an environment."""
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE environments
            SET build_status = $1,
                docker_image = COALESCE($2, docker_image),
                updated_at   = CURRENT_TIMESTAMP
            WHERE id = $3
            """,
            build_status,
            docker_image,
            environment_id,
        )


async def upsert_assignment_environment(
    pool: asyncpg.Pool,
    course_id: int,
    assignment_id: int,
    environment_id: str,
) -> None:
    """Insert or update the environment linked to a course/assignment pair."""
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO assignment_environments (course_id, assignment_id, environment_id)
            VALUES ($1, $2, $3)
            ON CONFLICT (course_id, assignment_id)
            DO UPDATE SET environment_id = EXCLUDED.environment_id,
                          created_at = CURRENT_TIMESTAMP
            """,
            course_id,
            assignment_id,
            environment_id,
        )


async def get_assignment_environment(
    pool: asyncpg.Pool,
    course_id: int,
    assignment_id: int,
) -> dict | None:
    """Return the environment linked to a course/assignment, or None."""
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT e.id, e.name, e.owner_id, e.language, e.language_version,
                   e.packages, e.file_structure, e.scripts,
                   e.docker_image, e.build_status,
                   e.created_at, e.updated_at
            FROM assignment_environments ae
            JOIN environments e ON e.id = ae.environment_id
            WHERE ae.course_id = $1 AND ae.assignment_id = $2
            """,
            course_id,
            assignment_id,
        )
    return _row_to_dict(row) if row else None


async def get_project_for_user(
    pool: asyncpg.Pool,
    user_id: str,
    course_id: int,
    assignment_id: int,
) -> dict | None:
    """Return the solo project for a user on a given course/assignment, or None."""
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT id, name, slug, user_id, group_canvas_id, environment_id,
                   course_id, assignment_id, container_name, working_dir,
                   docker_image, status, created_at, updated_at
            FROM projects
            WHERE user_id = $1 AND course_id = $2 AND assignment_id = $3
              AND group_canvas_id IS NULL
            """,
            user_id,
            course_id,
            assignment_id,
        )
    return _project_row_to_dict(row) if row else None


async def get_project_for_group(
    pool: asyncpg.Pool,
    group_canvas_id: int,
    course_id: int,
    assignment_id: int,
) -> dict | None:
    """Return the shared project for a Canvas group on a given course/assignment, or None."""
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT id, name, slug, user_id, group_canvas_id, environment_id,
                   course_id, assignment_id, container_name, working_dir,
                   docker_image, status, created_at, updated_at
            FROM projects
            WHERE group_canvas_id = $1 AND course_id = $2 AND assignment_id = $3
            """,
            group_canvas_id,
            course_id,
            assignment_id,
        )
    return _project_row_to_dict(row) if row else None


async def create_project(pool: asyncpg.Pool, data: dict) -> dict:
    """Insert a new project row and return it as a dict."""
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO projects
                (id, name, slug, user_id, group_canvas_id, environment_id,
                 course_id, assignment_id, container_name, working_dir,
                 docker_image, status)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
            RETURNING id, name, slug, user_id, group_canvas_id, environment_id,
                      course_id, assignment_id, container_name, working_dir,
                      docker_image, status, created_at, updated_at
            """,
            data["id"],
            data["name"],
            data["slug"],
            data["user_id"],
            data.get("group_canvas_id"),
            data["environment_id"],
            data["course_id"],
            data["assignment_id"],
            data["container_name"],
            data.get("working_dir", "/workspace"),
            data["docker_image"],
            data.get("status", "running"),
        )
    return _project_row_to_dict(row)


async def list_projects_for_assignment(
    pool: asyncpg.Pool,
    course_id: int,
    assignment_id: int,
) -> list[dict]:
    """Return every project for a course/assignment, joined with the owner user row."""
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT p.id, p.name, p.slug, p.user_id, p.group_canvas_id,
                   p.environment_id, p.course_id, p.assignment_id,
                   p.container_name, p.working_dir, p.docker_image, p.status,
                   p.created_at, p.updated_at,
                   u.display_name AS owner_display_name,
                   u.email        AS owner_email,
                   u.canvas_id    AS owner_canvas_id
            FROM projects p
            LEFT JOIN users u ON u.id = p.user_id
            WHERE p.course_id = $1 AND p.assignment_id = $2
            ORDER BY u.display_name NULLS LAST, p.created_at
            """,
            course_id,
            assignment_id,
        )
    return [_project_with_owner_to_dict(r) for r in rows]


async def get_project_by_slug_full(
    pool: asyncpg.Pool,
    slug: str,
) -> dict | None:
    """Return the full project row for a given slug, or None."""
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT id, name, slug, user_id, group_canvas_id, environment_id,
                   course_id, assignment_id, container_name, working_dir,
                   docker_image, status, created_at, updated_at
            FROM projects
            WHERE slug = $1
            """,
            slug,
        )
    return _project_row_to_dict(row) if row else None


async def update_project_status(
    pool: asyncpg.Pool,
    project_id: str,
    status: str,
) -> None:
    """Update the status of a project."""
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE projects SET status = $1, updated_at = CURRENT_TIMESTAMP
            WHERE id = $2
            """,
            status,
            project_id,
        )


def _project_with_owner_to_dict(row) -> dict:
    base = {
        "id": str(row["id"]),
        "name": row["name"],
        "slug": row["slug"],
        "user_id": str(row["user_id"]),
        "group_canvas_id": row["group_canvas_id"],
        "environment_id": str(row["environment_id"]),
        "course_id": row["course_id"],
        "assignment_id": row["assignment_id"],
        "container_name": row["container_name"],
        "working_dir": row["working_dir"],
        "docker_image": row["docker_image"],
        "status": row["status"],
        "created_at": row["created_at"].isoformat(),
        "updated_at": row["updated_at"].isoformat(),
    }
    if row["owner_display_name"] is not None or row["owner_email"] is not None:
        base["owner"] = {
            "display_name": row["owner_display_name"],
            "email": row["owner_email"],
            "canvas_id": int(row["owner_canvas_id"]) if row["owner_canvas_id"] is not None else None,
        }
    else:
        base["owner"] = None
    return base


def _project_row_to_dict(row) -> dict:
    return {
        "id": str(row["id"]),
        "name": row["name"],
        "slug": row["slug"],
        "user_id": str(row["user_id"]),
        "group_canvas_id": row["group_canvas_id"],
        "environment_id": str(row["environment_id"]),
        "course_id": row["course_id"],
        "assignment_id": row["assignment_id"],
        "container_name": row["container_name"],
        "working_dir": row["working_dir"],
        "docker_image": row["docker_image"],
        "status": row["status"],
        "created_at": row["created_at"].isoformat(),
        "updated_at": row["updated_at"].isoformat(),
    }


def _row_to_dict(row) -> dict:
    return {
        "id": str(row["id"]),
        "name": row["name"],
        "owner_id": str(row["owner_id"]),
        "language": row["language"],
        "language_version": row["language_version"],
        "packages": row["packages"],
        "file_structure": row["file_structure"],
        "scripts": row["scripts"],
        "docker_image": row["docker_image"],
        "build_status": row["build_status"],
        "created_at": row["created_at"].isoformat(),
        "updated_at": row["updated_at"].isoformat(),
    }
