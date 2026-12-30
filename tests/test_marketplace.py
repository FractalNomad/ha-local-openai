import json
from pathlib import Path


def test_marketplace_manifest_is_complete() -> None:
    manifest = json.loads(
        (Path(__file__).parents[1] / "custom_components/local_openai/manifest.json").read_text()
    )

    assert manifest["version"] == "1.0.0"
    assert manifest["issue_tracker"].startswith("https://")
    assert manifest["documentation"].startswith("https://")
    assert manifest["codeowners"]
    assert set(manifest["categories"]) <= {
        "ai_voice",
        "ai_voice.ai_models",
        "ai_voice.image_recognition",
        "ai_voice.speech",
        "ai_voice.voice_assistants",
    }
    assert manifest["connectivity"] == ["network"]
