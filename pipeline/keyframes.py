import argparse
import base64
import hashlib
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from pipeline.log import append_call, redact


ROOT = Path(__file__).resolve().parents[1]
STORYBOARD_PATH = ROOT / "storyboard.json"
OUTPUT_DIR = ROOT / "outputs" / "keyframes"
MODEL = "@cf/black-forest-labs/flux-1-schnell"
SIZE = "provider-default"
STEPS = 4
MAX_PROMPT_CHARACTERS = 2048
TIMEOUT_SECONDS = 120
MAX_CHARACTER_ATTEMPTS = 2
MAX_SHOT_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 1.0
SAFE_COMPOSITION = (
    "Keep the primary subject centered within a broad central safe area, with "
    "important details away from the edges so the image can be center-cropped "
    "for both 9:16 vertical and 16:9 horizontal framing."
)
S05_SYMBOLIC_PROMPT = (
    "Symbolic, non-graphic treatment framing inside a dim traditional rural "
    "Ethiopian hut: only the aged healer's weathered hands and a short wooden "
    "stick near a small hearth, warm firelight on the glowing ember and thin "
    "smoke, then the ember and charred wood in aftermath. Keep the boy's face, "
    "skin, contact, and injury out of frame. Center the hands, ember, and "
    "firelight for safe crops."
)


class CloudflareAPIError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        response_text: str = "",
        retryable: bool = False,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.response_text = response_text
        self.retryable = retryable


class KeyframeGenerationError(RuntimeError):
    pass


def _stable_hash(value: Any) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def cache_key(
    prompt: str,
    seed: int,
    model: str = MODEL,
    size: str = SIZE,
    steps: int = STEPS,
) -> str:
    return _stable_hash({
        "prompt": prompt,
        "seed": seed,
        "model": model,
        "size": size,
        "steps": steps,
    })


def character_seed(base_seed: int, character_index: int, candidate: int) -> int:
    if character_index < 0 or candidate not in (1, 2):
        raise ValueError("character_index must be non-negative and candidate must be 1 or 2")
    return base_seed + 100 + character_index * 2 + candidate


def _style_block(project: dict[str, Any]) -> str:
    palette = ", ".join(project.get("color_palette", []))
    return "\n".join(
        part
        for part in (
            f"Visual style: {project['visual_style']}",
            f"Color palette: {palette}" if palette else "",
            f"Cinematic direction: {project.get('cinematic_direction', '')}",
            SAFE_COMPOSITION,
        )
        if part
    )


def build_character_prompt(
    project: dict[str, Any],
    character: dict[str, Any],
) -> str:
    return "\n\n".join((
        _style_block(project),
        (
            f"Character: {character['display_name']}. "
            f"Appearance: {character['visual_description']}. "
            f"Continuity: {character.get('continuity', '')}"
        ),
        "Create a single centered character reference portrait.",
    ))


def build_shot_prompt(
    storyboard: dict[str, Any],
    shot: dict[str, Any],
) -> str:
    characters_by_id = {
        character["id"]: character
        for character in storyboard["characters"]
    }
    descriptions = []
    for character_id in shot.get("characters", []):
        character = characters_by_id.get(character_id)
        if character is None:
            raise ValueError(
                f"$.shots[{shot['id']}].characters references unknown character {character_id!r}"
            )
        descriptions.append(
            f"{character['display_name']}: {character['visual_description']}. "
            f"Continuity: {character.get('continuity', '')}"
        )
    parts = [_style_block(storyboard["project"])]
    if descriptions:
        parts.append("Character continuity:\n" + "\n".join(descriptions))
    parts.extend((
        f"Shot image description: {shot['image_prompt']}",
        "Do not render text, captions, labels, or lettering inside the image.",
    ))
    return "\n\n".join(parts)


def _s05_symbolic_prompt(storyboard: dict[str, Any], shot: dict[str, Any]) -> str:
    characters_by_id = {
        character["id"]: character
        for character in storyboard["characters"]
    }
    healer = characters_by_id.get("HEALER_ELDER")
    if healer is None:
        raise ValueError("$.characters is missing HEALER_ELDER for the S05 fallback")
    return "\n\n".join((
        _style_block(storyboard["project"]),
        (
            f"Traditional healer continuity: {healer['visual_description']}. "
            f"{healer.get('continuity', '')}"
        ),
        S05_SYMBOLIC_PROMPT,
    ))


def image_dimensions(data: bytes) -> tuple[str, int, int]:
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        width, height = struct.unpack(">II", data[16:24])
        if width and height:
            return ".png", width, height
        raise ValueError("Cloudflare returned a PNG with invalid dimensions")

    if data.startswith(b"\xff\xd8"):
        offset = 2
        start_of_frame = {
            0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
            0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
        }
        while offset < len(data):
            if data[offset] != 0xFF:
                offset += 1
                continue
            while offset < len(data) and data[offset] == 0xFF:
                offset += 1
            if offset >= len(data):
                break
            marker = data[offset]
            offset += 1
            if marker in {0xD8, 0xD9} or 0xD0 <= marker <= 0xD7:
                continue
            if offset + 2 > len(data):
                break
            segment_length = struct.unpack(">H", data[offset:offset + 2])[0]
            if segment_length < 2 or offset + segment_length > len(data):
                break
            if marker in start_of_frame and segment_length >= 7:
                height, width = struct.unpack(">HH", data[offset + 3:offset + 7])
                if width and height:
                    return ".jpg", width, height
                break
            offset += segment_length
        raise ValueError("Cloudflare returned a JPEG without readable dimensions")

    raise ValueError("Cloudflare returned an unrecognized image format")


def _cached_output(
    target_base: Path,
    expected_key: str,
) -> tuple[Path, dict[str, Any]] | None:
    for suffix in (".jpg", ".png"):
        target = target_base.with_suffix(suffix)
        metadata_path = target.with_suffix(target.suffix + ".json")
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if metadata.get("cache_key") == expected_key and target.is_file():
            return target, metadata
    return None


def _is_moderation_refusal(error: CloudflareAPIError) -> bool:
    text = error.response_text.lower()
    markers = (
        "moderation",
        "safety filter",
        "content filter",
        "policy violation",
        "unsafe content",
        "harmful content",
    )
    return any(marker in text for marker in markers)


def _request_image(
    prompt: str,
    token: str,
    account_id: str,
    *,
    timeout: int = TIMEOUT_SECONDS,
    urlopen: Any = urllib.request.urlopen,
) -> bytes:
    endpoint = (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{account_id}/ai/run/{MODEL}"
    )
    body = json.dumps({
        "prompt": prompt,
        "steps": STEPS,
    }).encode("utf-8")
    request = urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            raw_response = response.read()
    except urllib.error.HTTPError as exc:
        response_text = exc.read().decode("utf-8", errors="replace")
        retryable = exc.code in {408, 429} or 500 <= exc.code <= 599
        raise CloudflareAPIError(
            f"Cloudflare API HTTP {exc.code}: {response_text}",
            status_code=exc.code,
            response_text=response_text,
            retryable=retryable,
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise CloudflareAPIError(
            f"Cloudflare request failed: {type(exc).__name__}: {exc}",
            retryable=True,
        ) from exc

    try:
        payload = json.loads(raw_response.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        response_text = raw_response.decode("utf-8", errors="replace")
        raise CloudflareAPIError(
            f"Cloudflare returned invalid JSON: {response_text}",
            response_text=response_text,
        ) from exc
    if payload.get("success") is not True:
        response_text = json.dumps(
            payload.get("errors", payload),
            ensure_ascii=False,
            sort_keys=True,
        )
        raise CloudflareAPIError(
            f"Cloudflare API returned an unsuccessful response: {response_text}",
            response_text=response_text,
        )

    encoded_image = payload.get("result", {}).get("image")
    if not isinstance(encoded_image, str) or not encoded_image:
        raise CloudflareAPIError("Cloudflare response contained no result.image")
    try:
        return base64.b64decode(encoded_image, validate=True)
    except ValueError as exc:
        raise CloudflareAPIError(
            f"Cloudflare returned invalid base64 image data: {exc}"
        ) from exc


def _append_attempt(
    *,
    prompt: str,
    seed: int,
    asset_id: str,
    attempt: int,
    started: float,
    status: str,
    error: str | None,
    output_path: str | None,
    token: str,
    account_id: str,
    actual_dimensions: tuple[int, int] | None = None,
) -> None:
    params: dict[str, Any] = {
        "asset_id": asset_id,
        "prompt": prompt,
        "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "steps": STEPS,
        "size": SIZE,
        "attempt": attempt,
        "seed_applied": False,
        "actual_dimensions": (
            {"width": actual_dimensions[0], "height": actual_dimensions[1]}
            if actual_dimensions
            else None
        ),
        "neurons_used": "unknown; response does not report per-request usage",
    }
    append_call(
        stage="keyframes",
        provider="cloudflare_workers_ai",
        model=MODEL,
        params=params,
        seed=seed,
        latency_seconds=time.perf_counter() - started,
        status=status,
        error=error,
        cost_note=(
            "Actual Neuron usage unavailable in response; exact image-size "
            "billing is undocumented for the provider-default output."
        ),
        output_path=output_path,
        secrets=(token, account_id),
    )


def _save_image(
    target_base: Path,
    data: bytes,
    *,
    cache_key_value: str,
    prompt_sha256: str,
    seed: int,
    used_symbolic_fallback: bool,
) -> tuple[Path, int, int]:
    suffix, width, height = image_dimensions(data)
    target = target_base.with_suffix(suffix)
    metadata_path = target.with_suffix(target.suffix + ".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary_image = target.with_suffix(target.suffix + ".tmp")
    temporary_metadata = metadata_path.with_suffix(metadata_path.suffix + ".tmp")
    try:
        temporary_image.write_bytes(data)
        temporary_metadata.write_text(
            json.dumps({
                "cache_key": cache_key_value,
                "model": MODEL,
                "seed": seed,
                "seed_applied": False,
                "size": SIZE,
                "steps": STEPS,
                "width": width,
                "height": height,
                "prompt_sha256": prompt_sha256,
                "used_symbolic_fallback": used_symbolic_fallback,
            }, sort_keys=True, indent=2),
            encoding="utf-8",
        )
        temporary_image.replace(target)
        temporary_metadata.replace(metadata_path)
    except OSError:
        for temporary_path in (temporary_image, temporary_metadata):
            if temporary_path.exists():
                temporary_path.unlink()
        raise
    return target, width, height


def generate_asset(
    *,
    prompt: str,
    seed: int,
    target_base: Path,
    asset_id: str,
    token: str,
    account_id: str,
    max_attempts: int,
    attempt_offset: int = 0,
    refuse_overwrite: bool = False,
    is_s05: bool = False,
    storyboard: dict[str, Any] | None = None,
    shot: dict[str, Any] | None = None,
    urlopen: Any = urllib.request.urlopen,
    sleep: Any = time.sleep,
) -> tuple[Path, bool, tuple[int, int]]:
    if not prompt.strip() or len(prompt) > MAX_PROMPT_CHARACTERS:
        raise ValueError(
            f"{asset_id} prompt must contain 1-{MAX_PROMPT_CHARACTERS} characters"
        )
    if attempt_offset < 0:
        raise ValueError("attempt_offset must be non-negative")
    expected_key = cache_key(prompt, seed)
    cached = _cached_output(target_base, expected_key)
    if cached:
        path, metadata = cached
        return (
            path,
            True,
            (int(metadata["width"]), int(metadata["height"])),
        )
    if refuse_overwrite:
        existing = []
        for suffix in (".jpg", ".png"):
            image_path = target_base.with_suffix(suffix)
            for path in (image_path, Path(f"{image_path}.json")):
                if path.exists():
                    existing.append(path)
        if existing:
            raise KeyframeGenerationError(
                "Refusing to overwrite numbered attempt file(s): "
                + ", ".join(str(path) for path in existing)
            )

    active_prompt = prompt
    used_symbolic_fallback = False
    for attempt_index in range(1, max_attempts + 1):
        attempt_number = attempt_offset + attempt_index
        started = time.perf_counter()
        try:
            image_data = _request_image(
                active_prompt,
                token,
                account_id,
                timeout=TIMEOUT_SECONDS,
                urlopen=urlopen,
            )
            target, width, height = _save_image(
                target_base,
                image_data,
                cache_key_value=expected_key,
                prompt_sha256=hashlib.sha256(
                    active_prompt.encode("utf-8")
                ).hexdigest(),
                seed=seed,
                used_symbolic_fallback=used_symbolic_fallback,
            )
        except CloudflareAPIError as exc:
            _append_attempt(
                prompt=active_prompt,
                seed=seed,
                asset_id=asset_id,
                attempt=attempt_number,
                started=started,
                status="error",
                error=str(exc),
                output_path=None,
                token=token,
                account_id=account_id,
            )
            if (
                is_s05
                and not used_symbolic_fallback
                and _is_moderation_refusal(exc)
            ):
                if attempt_index == max_attempts:
                    raise KeyframeGenerationError(
                        f"S05 moderation refusal after {max_attempts} attempts: {exc}"
                    ) from exc
                if storyboard is None or shot is None:
                    raise KeyframeGenerationError(
                        "S05 moderation refusal requires storyboard fallback context"
                    ) from exc
                active_prompt = _s05_symbolic_prompt(storyboard, shot)
                if len(active_prompt) > MAX_PROMPT_CHARACTERS:
                    raise KeyframeGenerationError(
                        "S05 symbolic fallback prompt exceeds the Cloudflare "
                        f"limit of {MAX_PROMPT_CHARACTERS} characters"
                    ) from exc
                used_symbolic_fallback = True
                continue
            if exc.retryable and attempt_index < max_attempts:
                sleep(RETRY_DELAY_SECONDS * (2 ** (attempt_index - 1)))
                continue
            raise KeyframeGenerationError(str(exc)) from exc
        except Exception as exc:
            _append_attempt(
                prompt=active_prompt,
                seed=seed,
                asset_id=asset_id,
                attempt=attempt_number,
                started=started,
                status="error",
                error=f"{type(exc).__name__}: {exc}",
                output_path=None,
                token=token,
                account_id=account_id,
            )
            raise KeyframeGenerationError(
                f"Could not save generated image for {asset_id}: {exc}"
            ) from exc

        _append_attempt(
            prompt=active_prompt,
            seed=seed,
            asset_id=asset_id,
            attempt=attempt_number,
            started=started,
            status="ok",
            error=None,
            output_path=str(target.relative_to(ROOT)),
            token=token,
            account_id=account_id,
            actual_dimensions=(width, height),
        )
        return target, False, (width, height)

    raise AssertionError("unreachable retry loop exit")


def generate_character_candidates(
    storyboard: dict[str, Any],
    *,
    output_dir: Path = OUTPUT_DIR,
    token: str,
    account_id: str,
    urlopen: Any = urllib.request.urlopen,
    sleep: Any = time.sleep,
) -> list[Path]:
    project = storyboard["project"]
    base_seed = project["base_seed"]
    paths = []
    for character_index, character in enumerate(storyboard["characters"]):
        prompt = build_character_prompt(project, character)
        for candidate in (1, 2):
            seed = character_seed(base_seed, character_index, candidate)
            target_base = (
                output_dir / "characters" / character["id"]
                / f"candidate_{candidate:02d}_seed_{seed}"
            )
            path, was_cached, dimensions = generate_asset(
                prompt=prompt,
                seed=seed,
                target_base=target_base,
                asset_id=f"character:{character['id']}:candidate_{candidate:02d}",
                token=token,
                account_id=account_id,
                max_attempts=MAX_CHARACTER_ATTEMPTS,
                urlopen=urlopen,
                sleep=sleep,
            )
            state = "cached" if was_cached else "generated"
            print(
                f"{character['id']} candidate {candidate}: {state} "
                f"{path.relative_to(ROOT)} ({dimensions[0]}x{dimensions[1]})"
            )
            paths.append(path)
    return paths


def generate_shot(
    storyboard: dict[str, Any],
    shot: dict[str, Any],
    *,
    output_dir: Path = OUTPUT_DIR,
    token: str,
    account_id: str,
    attempt_number: int = 1,
    urlopen: Any = urllib.request.urlopen,
    sleep: Any = time.sleep,
) -> Path:
    if not 1 <= attempt_number <= MAX_SHOT_ATTEMPTS:
        raise ValueError(
            f"attempt_number must be between 1 and {MAX_SHOT_ATTEMPTS}"
        )
    prompt = build_shot_prompt(storyboard, shot)
    seed = shot.get("seed")
    if not isinstance(seed, int):
        raise ValueError(f"$.shots[{shot['id']}].seed must be an integer")
    target_name = (
        shot["id"]
        if attempt_number == 1
        else f"{shot['id']}_attempt{attempt_number:02d}"
    )
    path, was_cached, dimensions = generate_asset(
        prompt=prompt,
        seed=seed,
        target_base=output_dir / "shots" / target_name,
        asset_id=shot["id"],
        token=token,
        account_id=account_id,
        max_attempts=MAX_SHOT_ATTEMPTS if attempt_number == 1 else 1,
        attempt_offset=attempt_number - 1,
        refuse_overwrite=attempt_number > 1,
        is_s05=shot["id"] == "S05",
        storyboard=storyboard,
        shot=shot,
        urlopen=urlopen,
        sleep=sleep,
    )
    state = "cached" if was_cached else "generated"
    print(
        f"{shot['id']}: {state} {path.relative_to(ROOT)} "
        f"({dimensions[0]}x{dimensions[1]})"
    )
    return path


def _load_storyboard() -> dict[str, Any]:
    try:
        storyboard = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not read storyboard {STORYBOARD_PATH}: {exc}") from exc
    if not isinstance(storyboard.get("project"), dict):
        raise ValueError("$.project must be an object")
    if not isinstance(storyboard.get("characters"), list):
        raise ValueError("$.characters must be an array")
    if not isinstance(storyboard.get("shots"), list):
        raise ValueError("$.shots must be an array")
    return storyboard


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate FLUX.1 schnell keyframes")
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument(
        "--characters",
        action="store_true",
        help="Generate two candidate reference portraits for every storyboard character",
    )
    selection.add_argument("--shot", help="Generate one shot keyframe by shot ID")
    parser.add_argument(
        "--attempt",
        type=int,
        default=1,
        help="Shot attempt number (1-3); attempts 2 and 3 save to numbered files",
    )
    args = parser.parse_args(argv)
    if not 1 <= args.attempt <= MAX_SHOT_ATTEMPTS:
        parser.error(f"--attempt must be between 1 and {MAX_SHOT_ATTEMPTS}")
    if args.characters and args.attempt != 1:
        parser.error("--attempt can only be used with --shot")

    load_dotenv(ROOT / ".env")
    token = os.getenv("CLOUDFLARE_API_TOKEN", "")
    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
    missing = [
        name
        for name, value in (
            ("CLOUDFLARE_API_TOKEN", token),
            ("CLOUDFLARE_ACCOUNT_ID", account_id),
        )
        if not value
    ]
    if missing:
        print(
            "Missing required environment variable(s): " + ", ".join(missing),
            file=sys.stderr,
        )
        return 1

    try:
        storyboard = _load_storyboard()
        if args.characters:
            generate_character_candidates(
                storyboard,
                token=token,
                account_id=account_id,
            )
        else:
            shots = [
                shot for shot in storyboard["shots"]
                if shot.get("id") == args.shot
            ]
            if not shots:
                raise ValueError(f"Shot ID not found in storyboard: {args.shot}")
            generate_shot(
                storyboard,
                shots[0],
                token=token,
                account_id=account_id,
                attempt_number=args.attempt,
            )
    except Exception as exc:
        print(redact(str(exc), (token, account_id)), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
