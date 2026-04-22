"""Background task: poll Canvas assignment due dates and enforce read-only."""

import asyncio
import logging
from datetime import datetime, timezone

import httpx

from racketeer.db import db
from racketeer.services import redis_store
from racketeer.services.container_lifecycle import docker_client

logger = logging.getLogger(__name__)


async def _fetch_assignment(
    canvas_base_url: str,
    course_id,
    assignment_id,
    access_token: str,
) -> dict | None:
    """Fetch a single Canvas assignment. Returns None on error."""
    url = (
        f"{canvas_base_url.rstrip('/')}"
        f"/api/v1/courses/{course_id}/assignments/{assignment_id}"
    )
    headers = {"Authorization": f"Bearer {access_token}"}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(url, headers=headers)
            r.raise_for_status()
            return r.json()
    except httpx.HTTPStatusError as e:
        logger.warning(
            f"Canvas HTTP error fetching assignment {assignment_id} "
            f"for course {course_id}: {e.response.status_code}"
        )
        return None
    except Exception as e:
        logger.warning(
            f"Error fetching Canvas assignment {assignment_id}: {e}"
        )
        return None


async def _enforce_read_only(slug: str, container_name: str) -> None:
    """
    Apply read-only enforcement:
    1. Set readonly flag in Redis.
    2. Update DB.
    3. Run chmod -R a-w /workspace in the container.
    """
    await redis_store.set_readonly(slug)
    await db.set_project_read_only(slug, True)

    if docker_client is not None:
        try:
            from docker.errors import NotFound, APIError
            container = docker_client.containers.get(container_name)
            container.exec_run("chmod -R a-w /workspace")
            logger.info(
                f"Applied chmod -R a-w /workspace to container '{container_name}' "
                f"for slug '{slug}'"
            )
        except NotFound:
            logger.warning(
                f"Container '{container_name}' not found — skipping chmod"
            )
        except APIError as e:
            logger.error(f"Docker API error during chmod for '{container_name}': {e}")
        except Exception as e:
            logger.error(
                f"Unexpected error running chmod in '{container_name}': {e}",
                exc_info=True,
            )
    else:
        logger.warning("Docker client not available — skipping chmod enforcement")


async def run_due_date_monitor(settings) -> None:
    """
    Poll Canvas every due_date_poll_interval_seconds.

    For each active project with an assignment_id:
    - Fetch assignment details from Canvas.
    - If due_at < now (UTC), enforce read-only on the container.

    Errors for individual projects are caught so one failure doesn't
    block others. If canvas_base_url is not configured, the monitor
    simply logs a warning and skips polling.
    """
    if not settings.canvas_base_url:
        logger.warning(
            "RACKETEER_CANVAS_BASE_URL not configured — due date monitor is disabled"
        )
        return

    logger.info(
        f"Due date monitor started "
        f"(poll_interval={settings.due_date_poll_interval_seconds}s, "
        f"canvas_url={settings.canvas_base_url})"
    )

    while True:
        await asyncio.sleep(settings.due_date_poll_interval_seconds)

        try:
            projects = await db.get_active_projects_with_assignments()
        except Exception as e:
            logger.error(f"Failed to fetch active projects for due date check: {e}")
            continue

        if not projects:
            logger.debug("No active projects with assignments to check")
            continue

        now_utc = datetime.now(timezone.utc)

        for project in projects:
            slug = project["slug"]
            container_name = project["container_name"]
            course_id = project["course_id"]
            assignment_id = project["assignment_id"]

            try:
                # Skip if already read-only
                if await redis_store.is_readonly(slug):
                    continue

                # Get instructor token for this course
                access_token = await db.get_instructor_canvas_token(str(course_id))
                if not access_token:
                    logger.debug(
                        f"No instructor Canvas token found for course {course_id} "
                        f"(slug: {slug}) — skipping"
                    )
                    continue

                # Fetch assignment from Canvas
                assignment = await _fetch_assignment(
                    settings.canvas_base_url,
                    course_id,
                    assignment_id,
                    access_token,
                )
                if not assignment:
                    continue

                due_at_str = assignment.get("due_at")
                if not due_at_str:
                    logger.debug(
                        f"Assignment {assignment_id} (slug: {slug}) has no due_at"
                    )
                    continue

                # Parse due_at (Canvas returns ISO 8601 with Z suffix)
                due_at = datetime.fromisoformat(
                    due_at_str.replace("Z", "+00:00")
                )

                if due_at < now_utc:
                    logger.info(
                        f"Assignment {assignment_id} for slug '{slug}' is past due "
                        f"(due_at={due_at_str}) — enforcing read-only"
                    )
                    await _enforce_read_only(slug, container_name)

            except Exception as e:
                logger.error(
                    f"Error processing due date for slug '{slug}': {e}",
                    exc_info=True,
                )
