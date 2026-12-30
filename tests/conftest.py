"""Use real HA entities and a loopback-only HTTP server; never load cluster keys."""

import asyncio
import io
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from aiohttp import web
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component


@pytest.fixture
def hass_config_dir(tmp_path):
    (tmp_path / "custom_components").symlink_to(
        Path(__file__).resolve().parents[1] / "custom_components"
    )
    return str(tmp_path)


def make_wav(raw: bytes) -> bytes:
    with io.BytesIO() as buf:
        with wave.open(buf, "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", ""))
            wav.writeframes(raw)
        return buf.getvalue()


@dataclass
class Gateway:
    calls: list = field(default_factory=list)
    audio: bytes = make_wav(bytes(3200))
    release: asyncio.Event = field(default_factory=asyncio.Event)
    pause: bool = False
    status: int = 200
    malformed: bool = False
    config: dict[str, dict[str, Any]] = field(default_factory=dict)

    async def handle(self, request):
        self.calls.append(
            (request.method, request.path, request.headers.get("Authorization"))
        )
        if self.status != 200:
            return web.Response(status=self.status, text="private backend diagnostic")
        if request.path == "/speech/v1/audio/transcriptions":
            data = await request.post()
            self.upload = data["file"].file.read()
            self.stt_fields = (
                data["model"],
                data["language"],
                data["file"].content_type,
            )
            return web.json_response(
                {} if self.malformed else {"text": "What time is it?"}
            )
        data = await request.json()
        if request.path == "/agent/v1/chat/completions":
            self.chat = data
            return web.json_response(
                {
                    "choices": []
                    if self.malformed
                    else [{"message": {"content": "It is noon."}}]
                }
            )
        if request.path == "/speech/v1/audio/speech":
            self.tts = data
            if self.malformed:
                return web.json_response({"error": "not audio"})
            response = web.StreamResponse(headers={"Content-Type": "audio/wav"})
            await response.prepare(request)
            await response.write(self.audio[:44])
            if self.pause:
                await self.release.wait()
            await response.write(self.audio[44:])
            return response
        return web.Response(status=404)


@pytest.fixture
async def gateway(aiohttp_server, socket_enabled):
    mock = Gateway()
    app = web.Application()
    app.router.add_route("*", "/{path:.*}", mock.handle)
    server = await aiohttp_server(app, host="127.0.0.1")
    mock.config = {
        "chat": {
            "base_url": str(server.make_url("/agent/v1/")),
            "model": "test-agent",
            "api_key": "test-c",
        },
        "stt": {
            "base_url": str(server.make_url("/speech/v1")),
            "model": "test-whisper",
            "api_key": "test-s",
            "language": "en",
        },
        "tts": {
            "base_url": str(server.make_url("/speech/v1/")),
            "model": "voice",
            "voice": "file://trump-v2",
            "api_key": "test-t",
            "language": "en",
        },
    }
    try:
        yield mock
    finally:
        mock.release.set()


@pytest.fixture
async def entry(hass, enable_custom_integrations, gateway):
    assert await async_setup_component(hass, "homeassistant", {})
    flow = hass.config_entries.flow
    form = await flow.async_init("local_openai", context={"source": "user"})
    assert form["type"] == FlowResultType.FORM
    result = await flow.async_configure(form["flow_id"], gateway.config)
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert result["result"].state == ConfigEntryState.LOADED
    assert not gateway.calls, "Setup must not probe any backend"
    return result["result"]
