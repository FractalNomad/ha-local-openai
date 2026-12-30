"""Single-request WAV synthesis, with streaming and whole-file delivery."""

import asyncio
from collections.abc import AsyncGenerator
from typing import Any, ClassVar

from homeassistant.components import tts
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import LocalEntry
from .const import LANGUAGE, NAME, TTS, VOICE

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LocalEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([LocalSpeech(entry)])


class LocalSpeech(tts.TextToSpeechEntity):
    _attr_name = f"{NAME} Speech"
    _attr_supported_options: ClassVar = [VOICE]

    def __init__(self, entry: LocalEntry) -> None:
        self._attr_unique_id = f"{entry.entry_id}-tts"
        self._api = entry.runtime_data[TTS]
        config = entry.options[TTS]
        self._voice = config[VOICE]
        self._attr_default_options = {VOICE: self._voice}
        self._attr_default_language = config[LANGUAGE]
        self._attr_supported_languages = [config[LANGUAGE]]

    async def async_get_tts_stream(
        self, message: str, options: dict[str, Any]
    ) -> AsyncGenerator[bytes]:
        payload = {
            "model": self._api.model,
            "voice": options.get(VOICE, self._voice),
            "input": message,
            "response_format": "wav",
        }
        async with self._api.post("/audio/speech", json=payload) as res:
            try:
                head = await res.content.readexactly(12)
            except asyncio.IncompleteReadError:
                head = b""
            if head[:4] not in (b"RIFF", b"RF64") or head[8:12] != b"WAVE":
                raise HomeAssistantError("Speech endpoint did not return a WAV stream")
            yield head
            async for chunk in res.content.iter_chunked(16384):
                yield chunk

    async def async_stream_tts_audio(
        self, request: tts.TTSAudioRequest
    ) -> tts.TTSAudioResponse:
        # OpenAI speech needs a complete input string, not token fragments.
        message = "".join([part async for part in request.message_gen])
        return tts.TTSAudioResponse(
            "wav", self.async_get_tts_stream(message, request.options)
        )

    async def async_get_tts_audio(
        self, message: str, language: str, options: dict[str, Any]
    ) -> tuple[str, bytes]:
        return "wav", b"".join(
            [chunk async for chunk in self.async_get_tts_stream(message, options)]
        )
