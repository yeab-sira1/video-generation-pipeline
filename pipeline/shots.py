import argparse
import hashlib
import json
import math
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .media import MediaCommandError, run_command


ROOT = Path(__file__).resolve().parents[1]
STORYBOARD_PATH = ROOT / "storyboard.json"
OUTPUTS_DIR = ROOT / "outputs"
TIMING_PATH = OUTPUTS_DIR / "timing.json"
KEYFRAME_DIR = OUTPUTS_DIR / "keyframes" / "shots"
SHOT_OUTPUT_DIR = OUTPUTS_DIR / "shots"
FPS = 24
SUPPORTED_IMAGES = (".png", ".jpg", ".jpeg", ".webp", ".ppm")
MOTION_DIRECTIONS = (
    "push_in",
    "pull_out",
    "pan_left",
    "push_in",
    "pan_right",
    "pull_out",
    "pan_left",
    "push_in",
    "pan_right",
    "pull_out",
)
ZOOM_RATE_PER_FRAME = 0.0003
MAX_ZOOM = 1.08


class ShotPipelineError(RuntimeError):
    pass


@dataclass(frozen=True)
class ShotClip:
    shot_id: str
    aspect: str
    path: Path
    duration_s: float
    direction: str
    uses_placeholder: bool
    cache_hit: bool


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_timing(
    path: Path,
    expected_shot_ids: list[str],
) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ShotPipelineError(f"Could not read timing data at {path}: {exc}") from exc
    items = data.get("shots") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ShotPipelineError(f"Timing file {path} must contain a 'shots' list.")

    by_id: dict[str, dict[str, Any]] = {}
    for item in items:
        if not isinstance(item, dict):
            raise ShotPipelineError(f"Timing file {path} contains a non-object shot entry.")
        shot_id = item.get("shot_id")
        if not isinstance(shot_id, str) or not shot_id or shot_id in by_id:
            raise ShotPipelineError(
                f"Timing file {path} contains an empty or duplicate shot_id."
            )
        try:
            narration = float(item["narration_duration_s"])
            needed = float(item["shot_duration_needed_s"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ShotPipelineError(
                f"Timing entry for {shot_id} must have numeric narration and shot durations."
            ) from exc
        if not math.isfinite(narration) or not math.isfinite(needed):
            raise ShotPipelineError(f"Timing entry for {shot_id} must use finite durations.")
        if narration <= 0 or needed < narration:
            raise ShotPipelineError(
                f"Timing entry for {shot_id} has invalid narration or shot duration."
            )
        by_id[shot_id] = {
            "shot_id": shot_id,
            "narration_duration_s": narration,
            "shot_duration_needed_s": needed,
        }

    missing = [shot_id for shot_id in expected_shot_ids if shot_id not in by_id]
    extra = [shot_id for shot_id in by_id if shot_id not in expected_shot_ids]
    if missing or extra:
        raise ShotPipelineError(
            "Timing/storyboard shot IDs differ: "
            f"missing timing entries={missing}, unexpected timing entries={extra}."
        )
    return [by_id[shot_id] for shot_id in expected_shot_ids]


def frame_count(duration_s: float, fps: int = FPS) -> int:
    if duration_s <= 0 or fps <= 0:
        raise ValueError("Duration and frame rate must be positive.")
    return math.ceil(duration_s * fps)


def direction_for_order(order: int) -> str:
    if order < 0:
        raise ValueError("Shot order must not be negative.")
    return MOTION_DIRECTIONS[order % len(MOTION_DIRECTIONS)]


def zoompan_filter(
    width: int,
    height: int,
    frames: int,
    direction: str,
    fps: int = FPS,
) -> str:
    if width <= 0 or height <= 0 or frames <= 0 or fps <= 0:
        raise ValueError("Frame dimensions, count, and rate must be positive.")
    last_frame = max(frames - 1, 1)
    if direction == "push_in":
        zoom = f"min(1+on*{ZOOM_RATE_PER_FRAME},{MAX_ZOOM})"
        x = "iw/2-(iw/zoom/2)"
    elif direction == "pull_out":
        zoom = f"max({MAX_ZOOM}-on*{ZOOM_RATE_PER_FRAME},1)"
        x = "iw/2-(iw/zoom/2)"
    elif direction in {"pan_left", "pan_right"}:
        zoom = str(MAX_ZOOM)
        progress = f"on/{last_frame}"
        x = f"(iw-iw/zoom)*({progress})"
        if direction == "pan_right":
            x = f"(iw-iw/zoom)*(1-{progress})"
    else:
        raise ValueError(f"Unsupported motion direction: {direction}")
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},setsar=1,"
        f"zoompan=z='{zoom}':x='{x}':y='ih/2-(ih/zoom/2)':"
        f"d=1:s={width}x{height}:fps={fps}"
    )


def _find_keyframe(shot_id: str, keyframe_dir: Path) -> Path | None:
    for suffix in SUPPORTED_IMAGES:
        candidate = keyframe_dir / f"{shot_id}{suffix}"
        if candidate.is_file():
            return candidate
    return None


def _make_placeholder(
    shot_id: str,
    output_dir: Path,
    ffmpeg: str,
    log_path: Path | None,
) -> Path:
    path = output_dir / "keyframes" / "placeholders" / f"{shot_id}.png"
    if path.is_file():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        ffmpeg,
        "-hide_banner",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "color=c=0x252a34:s=1024x1024",
        "-frames:v",
        "1",
        str(path),
    ]
    run_command(
        command,
        stage="shots.create_placeholder_keyframe",
        output_path=path,
        log_path=log_path,
    )
    if not path.is_file():
        raise ShotPipelineError(f"FFmpeg did not create placeholder image {path}.")
    return path


def _cache_key(
    keyframe_path: Path,
    settings: dict[str, Any],
    uses_placeholder: bool,
) -> str:
    payload = {
        "keyframe_sha256": sha256_file(keyframe_path),
        "settings": settings,
        "uses_placeholder": uses_placeholder,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _write_cache_metadata(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def build_shots(
    storyboard: dict[str, Any],
    *,
    outputs_dir: Path = OUTPUTS_DIR,
    timing_path: Path | None = None,
    keyframe_dir: Path | None = None,
    ffmpeg: str | None = None,
    selected_shot_id: str | None = None,
    force: bool = False,
    placeholders: bool = False,
    log_path: Path | None = None,
) -> list[ShotClip]:
    ffmpeg = ffmpeg or shutil.which("ffmpeg")
    if ffmpeg is None:
        raise ShotPipelineError("ffmpeg not found on PATH; install FFmpeg and retry.")

    shots = storyboard.get("shots")
    if not isinstance(shots, list) or not shots:
        raise ShotPipelineError("Storyboard must contain at least one shot.")
    shot_ids = [shot.get("id") for shot in shots if isinstance(shot, dict)]
    if len(shot_ids) != len(shots) or any(not isinstance(value, str) for value in shot_ids):
        raise ShotPipelineError("Every storyboard shot must have a string ID.")
    if len(set(shot_ids)) != len(shot_ids):
        raise ShotPipelineError("Storyboard shot IDs must be unique.")
    if selected_shot_id is not None and selected_shot_id not in shot_ids:
        raise ShotPipelineError(f"Unknown shot ID: {selected_shot_id}")

    keyframe_dir = keyframe_dir or outputs_dir / "keyframes" / "shots"
    selected_ids = (
        [selected_shot_id]
        if selected_shot_id is not None
        else shot_ids
    )
    if not placeholders:
        missing_keyframes = [
            shot_id
            for shot_id in selected_ids
            if _find_keyframe(shot_id, keyframe_dir) is None
        ]
        if missing_keyframes:
            raise ShotPipelineError(
                "Missing real keyframes for shots: "
                + ", ".join(missing_keyframes)
                + f" (looked in {keyframe_dir}). Use --placeholders only for previews."
            )

    timing_entries = load_timing(
        timing_path or outputs_dir / "timing.json",
        shot_ids,
    )
    timings_by_id = {entry["shot_id"]: entry for entry in timing_entries}
    formats = storyboard.get("export", {}).get("formats", {})
    fps = int(storyboard.get("export", {}).get("fps", FPS))
    if fps != FPS:
        raise ShotPipelineError(
            f"Ken Burns rendering is fixed at {FPS} fps; storyboard requests {fps} fps."
        )

    results: list[ShotClip] = []
    for order, shot in enumerate(shots):
        shot_id = shot["id"]
        if selected_shot_id is not None and shot_id != selected_shot_id:
            continue
        timing = timings_by_id[shot_id]
        duration_s = float(timing["shot_duration_needed_s"])
        frames = frame_count(duration_s, fps)
        direction = direction_for_order(order)

        source = None if placeholders else _find_keyframe(shot_id, keyframe_dir)
        uses_placeholder = source is None
        if source is None:
            if not placeholders:
                raise ShotPipelineError(
                    f"Missing real keyframe for shot {shot_id}."
                )
            source = _make_placeholder(shot_id, outputs_dir, ffmpeg, log_path)

        for aspect in ("vertical", "horizontal"):
            try:
                dimensions = formats[aspect]
                width, height = int(dimensions["width"]), int(dimensions["height"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ShotPipelineError(
                    f"Storyboard export is missing valid {aspect} dimensions."
                ) from exc
            settings = {
                "aspect": aspect,
                "width": width,
                "height": height,
                "fps": fps,
                "frames": frames,
                "duration_s": duration_s,
                "direction": direction,
                "zoom_rate_per_frame": ZOOM_RATE_PER_FRAME,
                "max_zoom": MAX_ZOOM,
            }
            cache_key = _cache_key(source, settings, uses_placeholder)
            target_dir = outputs_dir / "shots" / aspect
            target_dir.mkdir(parents=True, exist_ok=True)
            target = target_dir / f"{shot_id}.mp4"
            metadata_path = target.with_suffix(".json")
            cache_hit = False
            if target.is_file() and metadata_path.is_file() and not force:
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                cache_hit = metadata.get("cache_key") == cache_key

            if not cache_hit:
                temporary = target.with_name(
                    f".{target.stem}.{cache_key[:12]}.tmp{target.suffix}"
                )
                command = [
                    ffmpeg,
                    "-hide_banner",
                    "-y",
                    "-loop",
                    "1",
                    "-framerate",
                    str(fps),
                    "-i",
                    str(source),
                    "-vf",
                    zoompan_filter(width, height, frames, direction, fps),
                    "-an",
                    "-frames:v",
                    str(frames),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "ultrafast",
                    "-crf",
                    "20",
                    "-pix_fmt",
                    "yuv420p",
                    "-r",
                    str(fps),
                    "-fps_mode",
                    "cfr",
                    str(temporary),
                ]
                try:
                    run_command(
                        command,
                        stage=f"shots.render.{aspect}",
                        output_path=target,
                        log_path=log_path,
                    )
                    if not temporary.is_file():
                        raise ShotPipelineError(
                            f"FFmpeg completed without creating clip {temporary}."
                        )
                    temporary.replace(target)
                except (MediaCommandError, ShotPipelineError):
                    if temporary.exists():
                        temporary.unlink()
                    raise
                _write_cache_metadata(
                    metadata_path,
                    {
                        "cache_key": cache_key,
                        "keyframe": str(source),
                        "keyframe_sha256": sha256_file(source),
                        "settings": settings,
                        "uses_placeholder": uses_placeholder,
                    },
                )
            results.append(
                ShotClip(
                    shot_id=shot_id,
                    aspect=aspect,
                    path=target,
                    duration_s=duration_s,
                    direction=direction,
                    uses_placeholder=uses_placeholder,
                    cache_hit=cache_hit,
                )
            )
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render cached Ken Burns shot clips")
    parser.add_argument("--shot", help="Render one storyboard shot")
    parser.add_argument(
        "--placeholders",
        action="store_true",
        help="Render using local placeholder keyframes, even if real keyframes exist",
    )
    parser.add_argument("--force", action="store_true", help="Ignore shot clip caches")
    args = parser.parse_args(argv)
    try:
        storyboard = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
        results = build_shots(
            storyboard,
            selected_shot_id=args.shot,
            placeholders=args.placeholders,
            force=args.force,
        )
    except (
        OSError,
        json.JSONDecodeError,
        KeyError,
        ValueError,
        ShotPipelineError,
        MediaCommandError,
    ) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    for result in results:
        state = "cache hit" if result.cache_hit else "rendered"
        source = "placeholder" if result.uses_placeholder else "keyframe"
        print(f"{result.shot_id} {result.aspect}: {state} ({source}) -> {result.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
