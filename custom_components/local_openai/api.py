"""Scoped transport: one base URL and bearer per endpoint, never session defaults."""

from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from typing import Any

import aiohttp
from homeassistant.exceptions import HomeAssistantError

from .const import API_KEY, BASE_URL, MODEL


class Endpoint:
    def __init__(
        self, session: aiohttp.ClientSession, config: Mapping[str, str]
    ) -> None:
        self._session = session
        self._base = config[BASE_URL].rstrip("/")
        self._key = config.get(API_KEY)
        self.model = config[MODEL]

    @asynccontextmanager
    async def post(
        self, path: str, **kwargs: Any
    ) -> AsyncIterator[aiohttp.ClientResponse]:
        headers = {"Authorization": f"Bearer {self._key}"} if self._key else {}
        try:
            async with self._session.post(
                self._base + path,
                headers=headers,
                allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=120, connect=10),
                **kwargs,
            ) as response:
                if not 200 <= response.status < 300:
                    # Do not expose headers, service error bodies or user input in logs.
                    raise HomeAssistantError(f"{path} returned HTTP {response.status}")
                yield response
        except TimeoutError:
            raise HomeAssistantError(f"{path} timed out") from None
        except (aiohttp.ClientError, ValueError, UnicodeError):
            raise HomeAssistantError(
                f"{path}: request failed or invalid response"
            ) from None
