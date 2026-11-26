import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any

from ..core.cache import CacheManager
from ..core.hashing import stable_hash

log = logging.getLogger("heritage-pipeline")


def ffmpeg_exists() -> bool:
    return shutil.which("ffmpeg") is not None


def build_ffmpeg_args(
    storyboard: dict[str, Any],
    shot_paths: list[Path],
    music_path: Path,
    output: Path,
    aspect: str,
) -> list[str]:
    """Build a safe FFmpeg argument list for a planned assembly."""
    if aspect not in {"vertical", "horizontal"}:
        raise ValueError(f"Unknown export aspect {aspect!r}.")
    if not shot_paths:
        raise ValueError("Assembly requires at least one shot clip.")
    if len(shot_paths) != len(storyboard["shots"]):
        raise ValueError("The number of shot clips must match storyboard shot count.")
    fmt = storyboard["export"]["formats"][aspect]
    fps = storyboard["export"]["fps"]
    args = ["ffmpeg", "-y"]
    for path in shot_paths:
        args.extend(["-i", str(path)])
    args.extend(["-i", str(music_path)])
    scaled = []
    for index, shot in enumerate(storyboard["shots"]):
        duration = float(shot["duration_s"])
        scaled.append(
            f"[{index}:v]scale={fmt['width']}:{fmt['height']}:"
            f"force_original_aspect_ratio=decrease,"
            f"pad={fmt['width']}:{fmt['height']}:({fmt['width']}-iw)/2:"
            f"({fmt['height']}-ih)/2,fps={fps},"
            f"tpad=stop_mode=clone:stop_duration={duration},"
            f"trim=duration={duration},setpts=PTS-STARTPTS,"
            f"format=yuv420p[v{index}]"
        )
    concat_inputs = "".join(f"[v{index}]" for index in range(len(shot_paths)))
    filter_parts = scaled + [
        f"{concat_inputs}concat=n={len(shot_paths)}:v=1:a=0[v]",
        f"[{len(shot_paths)}:a]anull[bed]",
    ]
    args.extend([
        "-filter_complex",
        ";".join(filter_parts),
        "-map", "[v]", "-map", "[bed]",
        "-t", str(sum(float(s["duration_s"]) for s in storyboard["shots"])),
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        str(output),
    ])
    return args


def cache_key(
    storyboard: dict[str, Any],
    expected_dependencies: dict[str, str],
) -> str:
    inputs = {
        "shot_order": [shot["id"] for shot in storyboard["shots"]],
        "export": storyboard["export"],
        "subtitles": [shot["english_subtitle"] for shot in storyboard["shots"]],
        "end_card": storyboard["export"]["end_card"],
        "dependencies": expected_dependencies,
    }
    return stable_hash(inputs)


def run(
    storyboard: dict[str, Any],
    outputs_dir: Path,
    cache: CacheManager,
    dry_run: bool,
    force: bool = False,
    expected_dependencies: dict[str, str] | None = None,
) -> list[tuple[str, str]]:
    final_dir = outputs_dir / "final"
    final_dir.mkdir(parents=True, exist_ok=True)
    results: list[tuple[str, str]] = []

    dependencies = [
        *[f"keyframe:{shot['id']}" for shot in storyboard["shots"]],
        *[f"motion:{shot['id']}" for shot in storyboard["shots"]],
        *[f"narration:{shot['id']}" for shot in storyboard["shots"]],
        "music:score",
    ]
    dependency_keys = expected_dependencies or {
        dependency: cache.entries.get(dependency, {}).get("key", "")
        for dependency in dependencies
    }
    key = cache_key(storyboard, dependency_keys)

    for aspect in ("vertical", "horizontal"):
        target = final_dir / f"heritage-short-{aspect}.mp4"
        asset_id = f"assembly:{aspect}"
        hit = cache.hit(asset_id, key, target)
        if hit and not force:
            log.info("Assembly cache hit: %s", aspect)
            results.append((aspect, "hit"))
            continue
        if dry_run:
            log.info("Assembly cache miss (dry-run): %s", aspect)
            results.append((aspect, "miss"))
            continue
        shot_paths = [outputs_dir / "shots" / f"{shot['id']}.mp4" for shot in storyboard["shots"]]
        music_path = outputs_dir / "music" / "score.wav"
        narration_paths = [
            outputs_dir / "narration" / f"{shot['id']}.wav"
            for shot in storyboard["shots"]
        ]
        missing = [path for path in shot_paths + narration_paths + [music_path] if not path.is_file()]
        if missing:
            raise RuntimeError(
                "Assembly requires generated assets; missing: "
                + ", ".join(str(path) for path in missing)
            )

        unsupported = []
        if any(shot["narration"] for shot in storyboard["shots"]):
            unsupported.append("narration mixing")
        if storyboard["export"]["subtitles"]["enabled"]:
            unsupported.append("subtitle rendering")
        if (
            storyboard["export"]["end_card"]["duration_s"] > 0
            or storyboard["export"]["end_card"]["ai_disclosure"]
        ):
            unsupported.append("end-card rendering")
        if unsupported:
            raise RuntimeError(
                "Assembly cannot produce a complete film yet; unimplemented: "
                + ", ".join(unsupported)
                + ". No output was written."
            )

        if not ffmpeg_exists():
            raise RuntimeError("ffmpeg not found on PATH; install FFmpeg and retry assembly.")

        cmd = build_ffmpeg_args(
            storyboard,
            shot_paths,
            music_path,
            target,
            aspect,
        )
        try:
            subprocess.run(cmd, check=True, capture_output=True)
        except subprocess.CalledProcessError as exc:
            stderr = exc.stderr
            diagnostic = (
                stderr.decode(errors="replace") if isinstance(stderr, bytes)
                else str(stderr or "")
            )
            raise RuntimeError(
                "FFmpeg assembly failed: "
                + diagnostic[:500]
            ) from exc
        if not target.is_file():
            raise RuntimeError(f"FFmpeg completed without creating the expected output: {target}")
        cache.record(asset_id, key, target, dependencies)
        log.info("Assembled %s", target)
        results.append((aspect, "miss"))
    return results
