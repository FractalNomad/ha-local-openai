"""Run HA Assist from post-wake PCM to a playable TTS media result."""

import io
import wave

from homeassistant.components import assist_pipeline, stt
from homeassistant.components.assist_pipeline.pipeline import (
    async_create_default_pipeline,
    async_update_pipeline,
)
from homeassistant.core import Context
from homeassistant.setup import async_setup_component


async def test_pipeline_after_wake(hass, entry, gateway, hass_client_no_auth):
    assert await async_setup_component(hass, "assist_pipeline", {})
    pipeline = await async_create_default_pipeline(
        hass, "stt.local_openai_transcription", "tts.local_openai_speech", "Office mock"
    )
    assert pipeline
    await async_update_pipeline(
        hass,
        pipeline,
        conversation_engine="conversation.local_openai_chat",
        prefer_local_intents=False,
    )
    events = []

    async def satellite_pcm():
        yield bytes(1920)

    await assist_pipeline.async_pipeline_from_audio_stream(
        hass,
        context=Context(),
        pipeline_id=pipeline.id,
        event_callback=events.append,
        stt_metadata=stt.SpeechMetadata(
            "en",
            stt.AudioFormats.WAV,
            stt.AudioCodecs.PCM,
            stt.AudioBitRates.BITRATE_16,
            stt.AudioSampleRates.SAMPLERATE_16000,
            stt.AudioChannels.CHANNEL_MONO,
        ),
        stt_stream=satellite_pcm(),
        tts_audio_output="wav",
    )
    assert not [e.data for e in events if e.type == "error"]
    output = next(e.data["tts_output"] for e in events if e.type == "tts-end")
    client = await hass_client_no_auth()
    async with client.get(output["url"]) as res:
        assert res.status == 200
        # HA/ffmpeg can rewrite the RIFF length for a streaming output pipe.
        with (
            wave.open(io.BytesIO(await res.read())) as played,
            wave.open(io.BytesIO(gateway.audio)) as expected,
        ):
            assert (
                played.getframerate(),
                played.getnchannels(),
                played.getsampwidth(),
            ) == (16000, 1, 2)
            assert played.readframes(expected.getnframes() + 1) == expected.readframes(
                expected.getnframes()
            )
    assert gateway.tts["input"] == "It is noon."
    assert gateway.tts["voice"] == "file://trump-v2"
