"""Canvas LMS OAuth2 and API client."""

from urllib.parse import urlencode

import httpx

_AUTH = "/login/oauth2/auth"
_TOKEN = "/login/oauth2/token"


def _next_link(link_header: str | None) -> str | None:
    if not link_header:
        return None
    for part in link_header.split(","):
        if 'rel="next"' in part:
            return part.split(";")[0].strip(" <>")
    return None


class CanvasOAuth2:
    def __init__(
        self, base_url: str, client_id: str, client_secret: str, redirect_uri: str
    ):
        self.base_url = base_url.rstrip("/")
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri

    def get_authorization_url(self, scope: str | None = None) -> str:
        params = {
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": self.redirect_uri,
        }
        if scope:
            params["scope"] = scope
        return f"{self.base_url}{_AUTH}?{urlencode(params)}"

    async def exchange_code_for_token(
        self, code: str, replace_tokens: bool = True
    ) -> dict:
        data = {
            "grant_type": "authorization_code",
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "redirect_uri": self.redirect_uri,
            "code": code,
        }
        if replace_tokens:
            data["replace_tokens"] = "1"
        async with httpx.AsyncClient() as client:
            r = await client.post(
                f"{self.base_url}{_TOKEN}",
                data=data,
                headers={"Accept": "application/json"},
            )
            r.raise_for_status()
            return r.json()

    async def refresh_access_token(self, refresh_token: str) -> dict:
        async with httpx.AsyncClient() as client:
            r = await client.post(
                f"{self.base_url}{_TOKEN}",
                data={
                    "grant_type": "refresh_token",
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "refresh_token": refresh_token,
                },
                headers={"Accept": "application/json"},
            )
            r.raise_for_status()
            return r.json()


class CanvasAPI:
    def __init__(self, base_url: str, access_token: str):
        self._url = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {access_token}"}

    async def _paginate(self, endpoint: str, **params: object) -> list:
        out: list = []
        url = f"{self._url}{endpoint}"
        while url:
            async with httpx.AsyncClient() as client:
                r = await client.get(
                    url,
                    headers=self._headers,
                    params=params if not out else None,  # type: ignore
                )
                r.raise_for_status()
                data = r.json()
                out.extend(data) if isinstance(data, list) else out.append(data)
                url = _next_link(r.headers.get("Link"))
        return out

    async def get_current_user(self) -> dict:
        async with httpx.AsyncClient() as client:
            r = await client.get(
                f"{self._url}/api/v1/users/self", headers=self._headers
            )
            r.raise_for_status()
            return r.json()

    async def get_user_courses(self) -> list:
        return await self._paginate("/api/v1/courses")

    async def get_course(self, course_id: int) -> dict:
        async with httpx.AsyncClient() as client:
            r = await client.get(
                f"{self._url}/api/v1/courses/{course_id}", headers=self._headers
            )
            r.raise_for_status()
            return r.json()

    async def get_course_assignments(self, course_id: int) -> list:
        return await self._paginate(f"/api/v1/courses/{course_id}/assignments")

    async def get_course_enrollments(
        self, course_id: int, include_group_ids: bool = False
    ) -> list:
        params = {"include[]": ["group_ids", "avatar_url"]} if include_group_ids else {}
        return await self._paginate(
            f"/api/v1/courses/{course_id}/enrollments", **params
        )

    async def get_course_users(self, course_id: int) -> list:
        return await self._paginate(f"/api/v1/courses/{course_id}/users")

    async def get_group_category_groups(self, group_category_id: int) -> list:
        return await self._paginate(
            f"/api/v1/group_categories/{group_category_id}/groups"
        )

    async def get_current_user_groups(self) -> list:
        return await self._paginate("/api/v1/users/self/groups")

    async def get_group_memberships(self, group_id: int) -> list:
        return await self._paginate(f"/api/v1/groups/{group_id}/memberships")
