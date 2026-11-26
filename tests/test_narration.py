import base64
import json
import wave
from io import BytesIO
from types import SimpleNamespace

import pytest

import pipeline.narration as narration


def make_wav() -> bytes:
    buffer = BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(24000)
        wav_file.writeframes(b"\x00\x00" * 24000)
    return buffer.getvalue()


class FakeClient:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = 0

    class Interactions:
        def __init__(self, parent):
            self.parent = parent

        def create(self, **kwargs):
            self.parent.calls += 1
            response = next(self.parent.responses)
            if isinstance(response, Exception):
                raise response
            return response

    @property
    def interactions(self):
        return self.Interactions(self)


def audio_response():
    return SimpleNamespace(
        output_audio=SimpleNamespace(data=base64.b64encode(make_wav()).decode("ascii"))
    )


def test_cache_key_depends_on_text_style_voice_and_model():
    initial = narration.cache_key("text", "style", "Sulafat", "model")
    assert initial != narration.cache_key("different", "style", "Sulafat", "model")
    assert initial != narration.cache_key("text", "different", "Sulafat", "model")
    assert initial != narration.cache_key("text", "style", "Kore", "model")
    assert initial != narration.cache_key("text", "style", "Sulafat", "different")


def test_generate_shot_logs_and_caches_success(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(narration, "ROOT", tmp_path)
    monkeypatch.setattr(narration, "append_call", lambda **kwargs: calls.append(kwargs))
    client = FakeClient([audio_response()])
    shot = {"id": "S01", "narration": "Amharic test text"}

    output_path, duration, was_cached = narration.generate_shot(
        shot, "warm and calm", client, output_dir=tmp_path / "narration"
    )

    assert output_path.is_file()
    assert duration == pytest.approx(1.0)
    assert not was_cached
    assert len(calls) == 1
    assert calls[0]["status"] == "ok"
    assert calls[0]["params"]["voice"] == "am-et-assistant-1"
    assert "Amharic test text" not in json.dumps(calls[0])

    cached_path, cached_duration, was_cached = narration.generate_shot(
        shot, "warm and calm", FakeClient([]), output_dir=tmp_path / "narration"
    )
    assert cached_path == output_path
    assert cached_duration == pytest.approx(1.0)
    assert was_cached


def test_generate_shot_retries_and_logs_each_attempt(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(narration, "ROOT", tmp_path)
    monkeypatch.setattr(narration, "append_call", lambda **kwargs: calls.append(kwargs))
    monkeypatch.setattr(narration.time, "sleep", lambda _: None)
    client = FakeClient([RuntimeError("temporary failure"), audio_response()])

    output_path, duration, was_cached = narration.generate_shot(
        {"id": "S01", "narration": "test"},
        "warm",
        client,
        output_dir=tmp_path / "narration",
    )

    assert output_path.is_file()
    assert duration == pytest.approx(1.0)
    assert not was_cached
    assert [call["status"] for call in calls] == ["error", "ok"]
    assert [call["params"]["attempt"] for call in calls] == [1, 2]


def test_generate_shot_fails_after_max_attempts_and_logs_each(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(narration, "ROOT", tmp_path)
    monkeypatch.setattr(narration, "append_call", lambda **kwargs: calls.append(kwargs))
    monkeypatch.setattr(narration.time, "sleep", lambda _: None)
    client = FakeClient([RuntimeError("failure")] * narration.MAX_ATTEMPTS)

    with pytest.raises(narration.NarrationGenerationError, match="after 3 attempts"):
        narration.generate_shot(
            {"id": "S01", "narration": "test"},
            "warm",
            client,
            output_dir=tmp_path / "narration",
        )

    assert [call["status"] for call in calls] == ["error", "error", "error"]
    assert [call["params"]["attempt"] for call in calls] == [1, 2, 3]
