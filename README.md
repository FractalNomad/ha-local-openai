# Local OpenAI for Home Assistant

One HA config entry provides a conversation agent, STT engine and TTS engine. Each uses its own API base, model and optional bearer key. There are no model lists, voice catalogs, discovery requests, setup probes or cloud fallbacks.

## Install and configure

1. Install from HACS or the Home Assistant Marketplace by adding [`FractalNomad/ha-local-openai`](https://github.com/FractalNomad/ha-local-openai) as a custom repository and installing its latest tagged release. For a manual installation, copy only `custom_components/local_openai/` into the **persistent HA config directory**, so the manifest is at `/config/custom_components/local_openai/manifest.json`. Restart HA Core.
2. [![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=local_openai)
3. Go to **Settings → Devices & services → Add integration → Local OpenAI**. Enter the three API **bases**, including `/v1` but **not** the operation path. The following are deployment examples, not built-in defaults:

   | Section | Base URL | Model | Voice |
   |---|---|---|---|
   | Conversation | `http://hermes-home-hermes-agent.ai.svc.cluster.local:8642/v1` | `hermes-agent` | — |
   | Speech to text | `http://agentgateway.ai.svc.cluster.local:3000/v1` | `whisper-1` | — |
   | Text to speech | `http://agentgateway.ai.svc.cluster.local:3000/v1` | `voice` | `file://trump-v2` |

   Enter each service's own key **without** the `Bearer ` prefix; leave blank if that service does not require one. Set each speech language tag to the one you want to select for that pipeline stage (for example `en`). Voice is literal text; it is neither a URL for HA to fetch nor a local file path.
4. Under **Settings → Voice assistants**, create or edit an assistant. Select **Local OpenAI Transcription**, **Local OpenAI Chat** and **Local OpenAI Speech**. For testing, turn off **Prefer handling commands locally** so the utterance reaches Hermes. Leave the pipeline voice unset to use the configured voice. Keep your existing local wake-word engine or on-device detection.
5. Assign this assistant to the **Office Dot** using its ESPHome assistant/pipeline selector. Keep the old assistant available until the new one passes the live check.

**To edit:** use **Configure** on the integration entry. Every field is editable. Blank keys retain existing credentials; **Remove stored bearer key** explicitly clears one. Saving reloads the entities with the same IDs. Protect HA's config storage and backups as they contain the keys. When using HTTP rather than HTTPS, keep the network path trusted.

## Live acceptance check (in-cluster HA only)

Wake the Dot and ask “What is the capital of Norway?” Check the assistant's debug trace: the STT stage should show the utterance, the conversation stage a Hermes reply, and the TTS stage a media URL. **Pass only if the Dot plays the reply in the selected voice.** For a voice or model change, try a fresh phrase to avoid HA's TTS cache.

- **401:** verify the caller is the authorized HA workload and the key belongs to that stage. An external curl with a valid key is not an authentication test for this installation.
- **403 on TTS:** check that the configured model matches the key's scope exactly. Changing the key cannot fix a wrong model name.
- **404:** check the base/path split. The integration appends `/chat/completions`, `/audio/transcriptions` or `/audio/speech` once.
- **Trace succeeds but no playback:** the Dot needs access to HA's media/proxy URL, **not** to the Kubernetes service DNS names. Check HA's internal URL and ESPHome playback logs. Keep ffmpeg available to HA for satellite format conversion.

## Wire behavior and limits

- **STT:** accepts Assist's 16 kHz, 16-bit mono PCM stream, writes one WAV header and uploads multipart `file`, `model` and base `language`. Expects JSON `{"text":"…"}`. Utterances are bounded at five minutes to limit memory usage.
- **Chat:** posts `model` and `messages`, reads `choices[0].message.content`. HA's chat log supplies turn history and isolates conversation IDs. Text only; this integration neither advertises HA tools nor executes tool calls.
- **TTS:** posts `model`, verbatim `voice`, `input` and `response_format: "wav"`. A per-call `voice` option overrides the entry value. HA's 2025.7+ entity hook is **`async_stream_tts_audio`**; it consumes the complete text, then delegates to `async_get_tts_stream` to stream one WAV response as bytes arrive. The whole-file fallback is `async_get_tts_audio`; it waits for all bytes **without blocking HA's event loop**. HA may convert the audio to the format requested by the satellite.
- **Transport:** HA's shared aiohttp session, per-request authorization, no redirects or credential probes. Errors occur only when the relevant stage is used.

## Mock tests

Tested with Home Assistant Core **2026.10.4**. With Python 3.14, a C/C++ toolchain (for HA's audio dependencies if wheels are unavailable), and `ffmpeg` on PATH:

```sh
uv venv --python 3.14
uv pip install -r requirements-test.txt
.venv/bin/pytest -q
```

Tests start a loopback OpenAI-compatible server and a temporary HA instance. They cover setup without probes, key isolation, options reload, multipart audio, chat history, literal and per-call voices, audio arriving before EOF, buffered TTS, HTTP failures and malformed replies. A pipeline test feeds post-wake PCM into HA Assist, runs STT → conversation → TTS, fetches HA's TTS proxy URL and checks the decoded samples. It does **not** exercise a physical wake word, the real services, or a speaker.
