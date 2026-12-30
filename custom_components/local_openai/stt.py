"""Transcribe Assist's raw PCM utterances as multipart WAV uploads."""

import io
import logging
import wave
from collections.abc import AsyncIterable
from typing import ClassVar

from aiohttp import FormData
from homeassistant.components import stt
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import LocalEntry
from .const import LANGUAGE, NAME, STT

PARALLEL_UPDATES = 0
_LOGGER = logging.getLogger(__name__)
# Five minutes at Assist's 16 kHz, 16-bit mono format.
MAX_PCM_BYTES = 300 * 16000 * 2


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LocalEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([LocalTranscription(entry)])


class LocalTranscription(stt.SpeechToTextEntity):
    _attr_name = f"{NAME} Transcription"
    supported_formats: ClassVar = [stt.AudioFormats.WAV]
    supported_codecs: ClassVar = [stt.AudioCodecs.PCM]
    supported_bit_rates: ClassVar = [stt.AudioBitRates.BITRATE_16]
    supported_sample_rates: ClassVar = [stt.AudioSampleRates.SAMPLERATE_16000]
    supported_channels: ClassVar = [stt.AudioChannels.CHANNEL_MONO]

    def __init__(self, entry: LocalEntry) -> None:
        self._attr_unique_id = f"{entry.entry_id}-stt"
        self._api = entry.runtime_data[STT]
        self._language = entry.options[STT][LANGUAGE]

    @property
    def supported_languages(self) -> list[str]:
        return [self._language]

    async def async_process_audio_stream(
        self, metadata: stt.SpeechMetadata, stream: AsyncIterable[bytes]
    ) -> stt.SpeechResult:
        failure = stt.SpeechResult(None, stt.SpeechResultState.ERROR)
        if not self.check_metadata(metadata):
            return failure
        with io.BytesIO() as audio:
            with wave.open(audio, "wb") as wav:
                wav.setparams(
                    (
                        metadata.channel.value,
                        metadata.bit_rate.value // 8,
                        metadata.sample_rate.value,
                        0,
                        "NONE",
                        "",
                    )
                )
                size = 0
                async for chunk in stream:
                    size += len(chunk)
                    if size > MAX_PCM_BYTES:
                        _LOGGER.warning(
                            "Transcription input exceeded the utterance limit"
                        )
                        return failure
                    wav.writeframesraw(chunk)
            if not size or size % 2:
                return failure
            form = FormData()
            form.add_field("model", self._api.model)
            form.add_field("language", metadata.language.split("-")[0])
            form.add_field(
                "file",
                audio.getvalue(),
                filename="utterance.wav",
                content_type="audio/wav",
            )
        try:
            async with self._api.post("/audio/transcriptions", data=form) as res:
                result = await res.json()
                if not isinstance(result, dict) or not isinstance(
                    result.get("text"), str
                ):
                    raise HomeAssistantError("Transcription response has no text field")
        except HomeAssistantError as err:
            _LOGGER.warning("Transcription failed: %s", err)
            return failure
        return stt.SpeechResult(result["text"], stt.SpeechResultState.SUCCESS)
