"""Configuration keys and platforms."""

from homeassistant.const import Platform

DOMAIN = "local_openai"
NAME = "Local OpenAI"
PLATFORMS = (Platform.CONVERSATION, Platform.TTS, Platform.STT)
CHAT = "chat"
TTS = "tts"
STT = "stt"
BASE_URL = "base_url"
API_KEY = "api_key"
MODEL = "model"
VOICE = "voice"
LANGUAGE = "language"
