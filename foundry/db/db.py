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
