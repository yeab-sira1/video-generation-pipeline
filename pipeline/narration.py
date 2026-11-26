import argparse
import base64
import hashlib
import json
import os
import sys
import time
import wave
from io import BytesIO
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai

from pipeline.log import append_call, redact


ROOT = Path(__file__).resolve().parents[1]
STORYBOARD_PATH = ROOT / "storyboard.json"
OUTPUT_DIR = ROOT / "outputs" / "narration"
MODEL = "gemini-3.8-flash-tts"
VOICE = "am-et-assistant-1"
MAX_ATTEMPTS = 3


class NarrationGenerationError(RuntimeError):
    pass


def cache_key(text: str, style: str, voice: str = VOICE, model: str = MODEL) -> str:
    payload = json.dumps(
        {"text": text, "style": style, "voice": voice, "model": model},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def wav_duration(audio: bytes) -> float:
    with wave.open(BytesIO(audio), "rb") as wav_file:
        if wav_file.getframerate() <= 0:
            raise ValueError("TTS returned WAV audio with an invalid sample rate")
        duration = wav_file.getnframes() / wav_file.getframerate()
        if duration <= 0:
            raise ValueError("TTS returned an empty WAV file")
        return duration


def cached_output(output_path: Path, expected_key: str) -> float | None:
    metadata_path = output_path.with_suffix(".wav.json")
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        audio = output_path.read_bytes()
    except (OSError, json.JSONDecodeError):
        return None

    if metadata.get("cache_key") != expected_key:
        return None

    try:
        return wav_duration(audio)
    except (wave.Error, EOFError, ValueError):
        return None


def generate_shot(
    shot: dict[str, Any],
    style: str,
    client: Any,
    *,
    output_dir: Path = OUTPUT_DIR,
    api_key: str = "",
) -> tuple[Path, float, bool]:
    shot_id = shot.get("id")
    text = shot.get("narration")
    if not isinstance(shot_id, str) or not shot_id:
        raise ValueError("Shot must have a non-empty id")
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"$.shots[{shot_id}].narration must be a non-empty string")
    if not isinstance(style, str) or not style.strip():
        raise ValueError("$.project.tts_style must be a non-empty string")

    output_path = output_dir / f"{shot_id}.wav"
    key = cache_key(text, style)
    duration = cached_output(output_path, key)
    if duration is not None:
        return output_path, duration, True

    request_input = [
        {
            "type": "user_input",
            "content": [
                {
                    "type": "text",
                    "text": text,
                    "annotations": [
                        {"type": "speech_metadata", "style": style}
                    ],
                }
            ],
        }
    ]
    response_format = {"type": "audio"}
    generation_config = {"speech_config": [{"voice": VOICE}]}
    params = {
        "shot_id": shot_id,
        "input_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "input_characters": len(text),
        "style": style,
        "voice": VOICE,
        "response_format": response_format,
        "generation_config": generation_config,
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        started = time.perf_counter()
        try:
            response = client.interactions.create(
                model=MODEL,
                input=request_input,
                response_format=response_format,
                generation_config=generation_config,
            )
            encoded_audio = response.output_audio.data
            if not encoded_audio:
                raise RuntimeError("Gemini returned no audio data")
            audio = base64.b64decode(encoded_audio, validate=True)
            duration = wav_duration(audio)
        except Exception as exc:
            latency = time.perf_counter() - started
            append_call(
                stage="narration",
                provider="gemini",
                model=MODEL,
                params={**params, "attempt": attempt},
                seed=None,
                latency_seconds=latency,
                status="error",
                error=str(exc),
                cost_note="unknown; account pricing and quota not checked",
                output_path=None,
                secrets=(api_key,),
            )
            if attempt == MAX_ATTEMPTS:
                raise NarrationGenerationError(
                    f"Gemini TTS failed for {shot_id} after {MAX_ATTEMPTS} attempts: {exc}"
                ) from exc
            time.sleep(2 ** (attempt - 1))
            continue

        latency = time.perf_counter() - started
        temp_audio_path = output_path.with_suffix(".wav.tmp")
        temp_metadata_path = output_path.with_suffix(".wav.json.tmp")
        try:
            temp_audio_path.write_bytes(audio)
            temp_metadata_path.write_text(
                json.dumps(
                    {
                        "cache_key": key,
                        "model": MODEL,
                        "voice": VOICE,
                    },
                    sort_keys=True,
                ),
                encoding="utf-8",
            )
            temp_audio_path.replace(output_path)
            temp_metadata_path.replace(output_path.with_suffix(".wav.json"))
        except Exception as exc:
            append_call(
                stage="narration",
                provider="gemini",
                model=MODEL,
                params={**params, "attempt": attempt},
                seed=None,
                latency_seconds=latency,
                status="error",
                error=str(exc),
                cost_note="unknown; account pricing and quota not checked",
                output_path=None,
                secrets=(api_key,),
            )
            for temporary_path in (temp_audio_path, temp_metadata_path):
                if temporary_path.exists():
                    temporary_path.unlink()
            raise NarrationGenerationError(
                f"Gemini TTS succeeded for {shot_id}, but saving the audio failed: {exc}"
            ) from exc

        append_call(
            stage="narration",
            provider="gemini",
            model=MODEL,
            params={**params, "attempt": attempt},
            seed=None,
            latency_seconds=latency,
            status="ok",
            error=None,
            cost_note="unknown; account pricing and quota not checked",
            output_path=str(output_path.relative_to(ROOT)),
            secrets=(api_key,),
        )
        return output_path, duration, False

    raise AssertionError("unreachable retry loop exit")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate storyboard narration WAVs")
    parser.add_argument("--shot", help="Generate only the requested shot ID")
    args = parser.parse_args(argv)

    load_dotenv(ROOT / ".env")
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("Missing required environment variable: GEMINI_API_KEY", file=sys.stderr)
        return 1

    try:
        storyboard = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
        project = storyboard["project"]
        shots = storyboard["shots"]
        style = project["tts_style"]
        if args.shot:
            selected = [shot for shot in shots if shot.get("id") == args.shot]
            if not selected:
                raise ValueError(f"Shot ID not found in storyboard: {args.shot}")
        else:
            selected = shots

        client = genai.Client(http_options={"api_version": "v1beta"})
        for shot in selected:
            output_path, duration, was_cached = generate_shot(
                shot, style, client, api_key=api_key
            )
            state = "cached" if was_cached else "generated"
            print(f"{shot['id']}: {state} {output_path.relative_to(ROOT)} ({duration:.3f}s)")
    except Exception as exc:
        print(redact(str(exc), (api_key,)), file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
