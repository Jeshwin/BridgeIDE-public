"""Resolves a user's per-course teacher role by asking Doorman.

Doorman's GET /api/courses/{course_id} endpoint already computes is_teacher from
the user's Canvas enrollments (or from users.is_teacher for dev users). This
module is the racketeer-side caller plus a small TTL cache so socket reconnects
don't repeatedly hit Canvas.
"""

import time
from typing import Optional

import aiohttp

from racketeer.utils.auth_jwt import decode_token
from racketeer.utils.logger import get_logger

logger = get_logger(__name__)

_CACHE_TTL_SECONDS = 300  # 5 minutes
_cache: dict[tuple[str, int], tuple[float, bool]] = {}


def _cache_get(user_id: str, course_id: int) -> Optional[bool]:
    entry = _cache.get((user_id, course_id))
    if not entry:
        return None
    expires_at, value = entry
    if time.monotonic() > expires_at:
        _cache.pop((user_id, course_id), None)
        return None
    return value


def _cache_set(user_id: str, course_id: int, value: bool) -> None:
    _cache[(user_id, course_id)] = (time.monotonic() + _CACHE_TTL_SECONDS, value)


async def is_teacher_for_course(token: str, course_id: int, doorman_url: str) -> bool:
    """Ask Doorman whether the JWT-bearing user is a teacher for this course.

    Fails closed: returns False on any error (network, non-200, malformed JSON).
    """
    payload = decode_token(token)
    if not payload or "sub" not in payload:
        return False
    user_id = str(payload["sub"])

    cached = _cache_get(user_id, course_id)
    if cached is not None:
        return cached

    url = f"{doorman_url.rstrip('/')}/api/courses/{course_id}"
    try:
        timeout = aiohttp.ClientTimeout(total=5)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(
                url, headers={"Authorization": f"Bearer {token}"}
            ) as resp:
                if resp.status != 200:
                    logger.warning(
                        "Doorman role lookup returned %s for course %s",
                        resp.status,
                        course_id,
                    )
                    return False
                data = await resp.json()
    except Exception as exc:
        logger.warning(
            "Doorman role lookup failed for course %s: %s", course_id, exc
        )
        return False

    is_teacher = bool(data.get("is_teacher"))
    _cache_set(user_id, course_id, is_teacher)
    return is_teacher
