import base64
import io
import json
import struct
import urllib.error

import pytest

from pipeline import keyframes


def png_image(width=640, height=480):
    return (
        b"\x89PNG\r\n\x1a\n"
        + b"\x00" * 8
        + struct.pack(">II", width, height)
        + b"\x00" * 8
    )


def cloudflare_response(image_bytes):
    return json.dumps({
        "success": True,
        "result": {"image": base64.b64encode(image_bytes).decode("ascii")},
    }).encode("utf-8")


def read_records(path):
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
    ]


@pytest.fixture
def storyboard():
    return {
        "project": {
            "base_seed": 2026,
            "visual_style": "Grounded ethnographic realism",
            "color_palette": ["terracotta", "charcoal"],
            "cinematic_direction": "Centered composition",
        },
        "characters": [
            {
                "id": "HEALER_ELDER",
                "display_name": "Traditional Healer",
                "visual_description": "Aged Ethiopian woman; face out of frame",
                "continuity": "Show weathered hands only",
            },
        ],
        "shots": [
            {
                "id": "S05",
                "seed": 2031,
                "characters": ["HEALER_ELDER"],
                "image_prompt": "Her hands hold an ember near a boy's temple.",
            },
        ],
    }


def test_seed_and_cache_key_include_required_inputs():
    assert keyframes.character_seed(2026, 0, 1) == 2127
    base = keyframes.cache_key("prompt", 9, size="provider-default")
    assert base != keyframes.cache_key("prompt", 10, size="provider-default")
    assert base != keyframes.cache_key("prompt", 9, size="1024x1024")


def test_character_and_shot_prompts_keep_subject_centered(storyboard):
    character = keyframes.build_character_prompt(
        storyboard["project"],
        storyboard["characters"][0],
    )
    shot = keyframes.build_shot_prompt(storyboard, storyboard["shots"][0])
    assert "Grounded ethnographic realism" in character
    assert "face out of frame" in character
    assert "center-cropped" in shot
    assert "weathered hands only" in shot


def test_shot_generation_keeps_seed_in_metadata_but_omits_unsupported_rest_field(
    tmp_path, monkeypatch, storyboard
):
    image = png_image(640, 480)
    request_payloads = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return cloudflare_response(image)

    def fake_urlopen(request, timeout):
        request_payloads.append(json.loads(request.data.decode("utf-8")))
        assert timeout == keyframes.TIMEOUT_SECONDS
        return Response()

    runs_log = tmp_path / "runs.jsonl"
    monkeypatch.setattr(keyframes, "ROOT", tmp_path)
    original_append = keyframes.append_call
    monkeypatch.setattr(
        keyframes,
        "append_call",
        lambda **kwargs: original_append(**{**kwargs, "log_path": runs_log}),
    )
    path = keyframes.generate_shot(
        storyboard,
        storyboard["shots"][0],
        output_dir=tmp_path / "outputs" / "keyframes",
        token="test-token",
        account_id="test-account",
        urlopen=fake_urlopen,
        sleep=lambda _: None,
    )
    assert "seed" not in request_payloads[0]
    assert request_payloads[0]["steps"] == 4
    assert path.suffix == ".png"
    assert path.read_bytes() == image
    metadata = json.loads(
        path.with_suffix(path.suffix + ".json").read_text(encoding="utf-8")
    )
    assert metadata["seed"] == 2031
    assert metadata["seed_applied"] is False
    record = read_records(runs_log)[0]
    assert record["status"] == "ok"
    assert record["seed"] == 2031
    assert record["params"]["seed_applied"] is False
    assert record["params"]["actual_dimensions"] == {
        "width": 640,
        "height": 480,
    }
    assert "test-token" not in runs_log.read_text(encoding="utf-8")


def test_numbered_shot_retry_preserves_prior_asset_and_logs_attempt_number(
    tmp_path, monkeypatch, storyboard
):
    image = png_image()
    request_payloads = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return cloudflare_response(image)

    def fake_urlopen(request, timeout):
        request_payloads.append(json.loads(request.data.decode("utf-8")))
        return Response()

    outputs = tmp_path / "outputs" / "keyframes"
    original = outputs / "shots" / "S05.jpg"
    original.parent.mkdir(parents=True)
    original.write_bytes(b"original")
    runs_log = tmp_path / "runs.jsonl"
    monkeypatch.setattr(keyframes, "ROOT", tmp_path)
    original_append = keyframes.append_call
    monkeypatch.setattr(
        keyframes,
        "append_call",
        lambda **kwargs: original_append(**{**kwargs, "log_path": runs_log}),
    )

    shot = storyboard["shots"][0]
    path = keyframes.generate_shot(
        storyboard,
        shot,
        output_dir=outputs,
        token="test-token",
        account_id="test-account",
        attempt_number=2,
        urlopen=fake_urlopen,
        sleep=lambda _: None,
    )

    assert path.name == "S05_attempt02.png"
    assert original.read_bytes() == b"original"
    assert request_payloads[0]["prompt"] == keyframes.build_shot_prompt(
        storyboard, shot
    )
    assert "seed" not in request_payloads[0]
    record = read_records(runs_log)[0]
    assert record["params"]["attempt"] == 2
    assert record["status"] == "ok"


def test_numbered_shot_retry_refuses_to_overwrite_an_existing_uncached_asset(
    tmp_path, storyboard
):
    outputs = tmp_path / "outputs" / "keyframes"
    existing = outputs / "shots" / "S05_attempt02.jpg"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"earlier retry")
    calls = []

    with pytest.raises(keyframes.KeyframeGenerationError, match="Refusing to overwrite"):
        keyframes.generate_shot(
            storyboard,
            storyboard["shots"][0],
            output_dir=outputs,
            token="test-token",
            account_id="test-account",
            attempt_number=2,
            urlopen=lambda *args, **kwargs: calls.append(args),
        )

    assert existing.read_bytes() == b"earlier retry"
    assert calls == []


def test_timeout_retry_is_logged_and_cache_prevents_another_call(
    tmp_path, monkeypatch, storyboard
):
    image = png_image()
    calls = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return cloudflare_response(image)

    def fake_urlopen(request, timeout):
        calls.append(request)
        if len(calls) == 1:
            raise urllib.error.URLError("temporary timeout")
        return Response()

    runs_log = tmp_path / "runs.jsonl"
    original_append = keyframes.append_call
    monkeypatch.setattr(keyframes, "ROOT", tmp_path)
    monkeypatch.setattr(
        keyframes,
        "append_call",
        lambda **kwargs: original_append(**{**kwargs, "log_path": runs_log}),
    )
    shot = storyboard["shots"][0]
    args = {
        "prompt": keyframes.build_shot_prompt(storyboard, shot),
        "seed": shot["seed"],
        "target_base": tmp_path / "outputs" / "keyframes" / "shots" / "S05",
        "asset_id": "S05",
        "token": "test-token",
        "account_id": "test-account",
        "max_attempts": 3,
        "is_s05": True,
        "storyboard": storyboard,
        "shot": shot,
        "urlopen": fake_urlopen,
        "sleep": lambda _: None,
    }
    first = keyframes.generate_asset(**args)
    second = keyframes.generate_asset(**args)
    assert first[1] is False
    assert second[1] is True
    assert len(calls) == 2
    assert [row["status"] for row in read_records(runs_log)] == ["error", "ok"]


def test_s05_moderation_refusal_uses_symbolic_prompt_and_preserves_error(
    tmp_path, monkeypatch, storyboard
):
    image = png_image(512, 512)
    prompts = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return cloudflare_response(image)

    def fake_urlopen(request, timeout):
        prompts.append(json.loads(request.data.decode("utf-8"))["prompt"])
        if len(prompts) == 1:
            raise urllib.error.HTTPError(
                request.full_url,
                400,
                "Refused",
                hdrs={},
                fp=io.BytesIO(
                    b'{"errors":[{"message":"Moderation blocked this image"}]}'
                ),
            )
        return Response()

    runs_log = tmp_path / "runs.jsonl"
    original_append = keyframes.append_call
    monkeypatch.setattr(keyframes, "ROOT", tmp_path)
    monkeypatch.setattr(
        keyframes,
        "append_call",
        lambda **kwargs: original_append(**{**kwargs, "log_path": runs_log}),
    )
    shot = storyboard["shots"][0]
    path, cached, _ = keyframes.generate_asset(
        prompt=keyframes.build_shot_prompt(storyboard, shot),
        seed=shot["seed"],
        target_base=tmp_path / "outputs" / "keyframes" / "shots" / "S05",
        asset_id="S05",
        token="test-token",
        account_id="test-account",
        max_attempts=3,
        is_s05=True,
        storyboard=storyboard,
        shot=shot,
        urlopen=fake_urlopen,
        sleep=lambda _: None,
    )
    records = read_records(runs_log)
    assert path.is_file()
    assert cached is False
    assert len(prompts) == 2
    assert "hands" in prompts[1]
    assert "aftermath" in prompts[1]
    assert records[0]["status"] == "error"
    assert "Moderation blocked this image" in records[0]["error"]
    assert records[1]["status"] == "ok"


def test_image_dimensions_reject_unknown_format():
    with pytest.raises(ValueError, match="unrecognized image format"):
        keyframes.image_dimensions(b"not an image")


def test_oversized_prompt_is_rejected_before_provider_request(tmp_path):
    calls = []
    with pytest.raises(ValueError, match="must contain"):
        keyframes.generate_asset(
            prompt="x" * (keyframes.MAX_PROMPT_CHARACTERS + 1),
            seed=1,
            target_base=tmp_path / "asset",
            asset_id="S01",
            token="test-token",
            account_id="test-account",
            max_attempts=1,
            urlopen=lambda *args, **kwargs: calls.append(args),
        )
    assert calls == []
