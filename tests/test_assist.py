"""Exercise the HA provider contracts at the HTTP boundary."""

import asyncio
import io
import wave

import pytest
from homeassistant.components import conversation, stt, tts
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError


async def chunks(*parts):
    for part in parts:
        yield part


def metadata():
    return stt.SpeechMetadata(
        "en",
        stt.AudioFormats.WAV,
        stt.AudioCodecs.PCM,
        stt.AudioBitRates.BITRATE_16,
        stt.AudioSampleRates.SAMPLERATE_16000,
        stt.AudioChannels.CHANNEL_MONO,
    )


async def converse(hass, text, session=None):
    return await conversation.async_converse(
        hass,
        text,
        session,
        Context(),
        language="en",
        agent_id="conversation.local_openai_chat",
    )


async def test_assist_round_trip(hass, entry, gateway):
    mic = stt.async_get_speech_to_text_engine(hass, "stt.local_openai_transcription")
    pcm = bytes(range(200)) * 5
    heard = await mic.internal_async_process_audio_stream(
        metadata(), chunks(pcm[:500], pcm[500:])
    )
    assert heard.result == stt.SpeechResultState.SUCCESS
    assert gateway.stt_fields == ("test-whisper", "en", "audio/wav")
    with wave.open(io.BytesIO(gateway.upload)) as wav:
        assert wav.getparams()[:4] == (1, 2, 16000, len(pcm) // 2)
        assert wav.readframes(wav.getnframes()) == pcm

    result = await converse(hass, heard.text)
    speech = result.response.speech["plain"]["speech"]
    assert speech == "It is noon."
    assert gateway.chat == {
        "model": "test-agent",
        "messages": [{"role": "user", "content": heard.text}],
    }

    speaker = tts.get_engine_instance(hass, "tts.local_openai_speech")
    gateway.pause = True
    response = await speaker.internal_async_stream_tts_audio(
        tts.TTSAudioRequest("en", {}, chunks(speech[:3], speech[3:]))
    )
    assert response.extension == "wav"
    try:
        first = await asyncio.wait_for(anext(response.data_gen), timeout=3)
        assert first.startswith(b"RIFF")  # before EOF / the second server write
    finally:
        gateway.release.set()
    assert first + b"".join([c async for c in response.data_gen]) == gateway.audio
    assert gateway.tts == {
        "model": "voice",
        "voice": "file://trump-v2",
        "input": speech,
        "response_format": "wav",
    }
    assert gateway.calls == [
        ("POST", "/speech/v1/audio/transcriptions", "Bearer test-s"),
        ("POST", "/agent/v1/chat/completions", "Bearer test-c"),
        ("POST", "/speech/v1/audio/speech", "Bearer test-t"),
    ]

    await converse(hass, "And now?", result.conversation_id)
    assert gateway.chat["messages"] == [
        {"role": "user", "content": heard.text},
        {"role": "assistant", "content": speech},
        {"role": "user", "content": "And now?"},
    ]
    await converse(hass, "New conversation")
    assert gateway.chat["messages"] == [{"role": "user", "content": "New conversation"}]


async def test_options_reload_and_buffered_tts(hass, entry, gateway):
    old = tts.get_engine_instance(hass, "tts.local_openai_speech")
    options = hass.config_entries.options
    form = await options.async_init(entry.entry_id)
    values = {k: dict(v) for k, v in gateway.config.items()}
    values["chat"].pop("api_key")
    values["chat"]["clear_key"] = True
    values["stt"].pop("api_key")
    values["tts"].update(
        model="custom:2",
        voice="file://New Voice?x=%2F",
        api_key="replacement",
        language="es",
    )
    await options.async_configure(form["flow_id"], values)
    await hass.async_block_till_done()
    assert entry.options["stt"]["api_key"] == "test-s"
    assert "api_key" not in entry.options["chat"]
    assert not gateway.calls
    new = tts.get_engine_instance(hass, old.entity_id)
    assert (
        new is not old
        and new.unique_id == old.unique_id
        and new.default_language == "es"
    )
    assert await new.async_get_tts_audio("Hola", "es", {}) == ("wav", gateway.audio)
    assert (
        gateway.tts["voice"] == "file://New Voice?x=%2F"
        and gateway.tts["model"] == "custom:2"
    )
    assert gateway.calls[-1][-1] == "Bearer replacement"
    await new.async_get_tts_audio("Hola", "es", {"voice": "file://override"})
    assert gateway.tts["voice"] == "file://override"
    await converse(hass, "Hello")
    assert gateway.calls[-1][-1] is None


@pytest.mark.parametrize("status,malformed", [(401, False), (403, False), (200, True)])
async def test_runtime_errors(hass, entry, gateway, status, malformed):
    gateway.status, gateway.malformed = status, malformed
    result = await converse(hass, "Hello")
    assert result.response.error_code
    speaker = tts.get_engine_instance(hass, "tts.local_openai_speech")
    with pytest.raises(
        HomeAssistantError, match="WAV stream" if malformed else f"HTTP {status}"
    ):
        await speaker.async_get_tts_audio("Hello", "en", {})
    mic = stt.async_get_speech_to_text_engine(hass, "stt.local_openai_transcription")
    assert (
        await mic.async_process_audio_stream(metadata(), chunks(bytes(128)))
    ).result == stt.SpeechResultState.ERROR
