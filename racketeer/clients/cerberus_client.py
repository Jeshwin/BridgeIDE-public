"""Async HTTP client for communicating with the Cerberus container lifecycle service."""

import logging

import httpx

logger = logging.getLogger(__name__)


class CerberusClient:
    """Async client for the Cerberus container lifecycle API."""

    def __init__(self, base_url: str, internal_token: str):
        """
        Initialize CerberusClient.

        Args:
            base_url: Base URL of the Cerberus service (e.g. http://cerberus:3336)
            internal_token: Shared secret for X-Internal-Token header
        """
        self.base_url = base_url.rstrip("/")
        self.headers = {"X-Internal-Token": internal_token}
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            headers=self.headers,
            timeout=30.0,
        )

    async def start_container(self, slug: str) -> dict:
        """
        Ask Cerberus to start the container for the given project slug.

        Returns the JSON response dict from Cerberus.
        """
        try:
            r = await self._client.post(f"/containers/{slug}/start")
            r.raise_for_status()
            return r.json()
        except httpx.HTTPStatusError as e:
            logger.error(
                f"Cerberus start_container error for '{slug}': "
                f"{e.response.status_code} {e.response.text}"
            )
            raise
        except Exception as e:
            logger.error(f"Cerberus start_container unexpected error for '{slug}': {e}")
            raise

    async def stop_container(self, slug: str, reason: str = "manual") -> dict:
        """
        Ask Cerberus to stop the container for the given project slug.

        Returns the JSON response dict from Cerberus.
        """
        try:
            r = await self._client.post(
                f"/containers/{slug}/stop",
                json={"reason": reason},
            )
            r.raise_for_status()
            return r.json()
        except httpx.HTTPStatusError as e:
            logger.error(
                f"Cerberus stop_container error for '{slug}': "
                f"{e.response.status_code} {e.response.text}"
            )
            raise
        except Exception as e:
            logger.error(f"Cerberus stop_container unexpected error for '{slug}': {e}")
            raise

    async def get_status(self, slug: str) -> dict:
        """
        Get container status from Cerberus for the given project slug.

        Returns the JSON response dict from Cerberus.
        """
        try:
            r = await self._client.get(f"/containers/{slug}/status")
            r.raise_for_status()
            return r.json()
        except httpx.HTTPStatusError as e:
            logger.error(
                f"Cerberus get_status error for '{slug}': "
                f"{e.response.status_code} {e.response.text}"
            )
            raise
        except Exception as e:
            logger.error(f"Cerberus get_status unexpected error for '{slug}': {e}")
            raise

    async def heartbeat(self, slug: str) -> dict:
        """
        Send a heartbeat for the given project slug.

        Returns {"ok": True, "read_only": bool}.
        """
        try:
            r = await self._client.post(f"/containers/{slug}/heartbeat")
            r.raise_for_status()
            return r.json()
        except httpx.HTTPStatusError as e:
            logger.error(
                f"Cerberus heartbeat error for '{slug}': "
                f"{e.response.status_code} {e.response.text}"
            )
            raise
        except Exception as e:
            logger.error(f"Cerberus heartbeat unexpected error for '{slug}': {e}")
            raise

    async def aclose(self) -> None:
        """Close the underlying httpx client."""
        await self._client.aclose()
