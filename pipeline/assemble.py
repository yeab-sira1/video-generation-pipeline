import argparse
import hashlib
import json
import math
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .media import MediaCommandError, create_placeholder_music, run_command
from .shots import (
    OUTPUTS_DIR,
    STORYBOARD_PATH,
    ShotClip,
    ShotPipelineError,
    build_shots,
    load_timing,
    sha256_file,
)


ROOT = Path(__file__).resolve().parents[1]
FPS = 24
SUBTITLE_MAX_CHARS = 40
VOICE_TARGET_LUFS = -23
SIDECHAIN_THRESHOLD = 0.02
SIDECHAIN_RATIO = 6
SIDECHAIN_ATTACK_MS = 300
SIDECHAIN_RELEASE_MS = 1500
FINAL_TARGET_LUFS = -14
FINAL_TRUE_PEAK_DB = -1


class FilmAssemblyError(RuntimeError):
    pass


def _end_card_duration_s(storyboard: dict[str, Any]) -> float:
    try:
        value = storyboard["export"]["end_card"]["duration_s"]
    except (KeyError, TypeError) as exc:
        raise FilmAssemblyError(
            "Storyboard export.end_card.duration_s is required."
        ) from exc
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        or value <= 0
    ):
        raise FilmAssemblyError(
            "Storyboard export.end_card.duration_s must be a positive finite number."
        )
    return float(value)


@dataclass(frozen=True)
class RenderMetrics:
    aspect: str
    path: Path
    duration_s: float
    integrated_lufs: float
    true_peak_dbfs: float
    end_card_duration_s: float
    cache_hit: bool


def wrap_subtitle_text(text: str, max_chars: int = SUBTITLE_MAX_CHARS) -> list[str]:
    if max_chars <= 0:
        raise ValueError("Subtitle character limit must be positive.")
    if not text.strip():
        return []

    lines: list[str] = []
    current = ""
    for word in text.split():
        pieces = [
            word[index : index + max_chars]
            for index in range(0, len(word), max_chars)
        ]
        for piece in pieces:
            candidate = f"{current} {piece}".strip()
            if len(candidate) <= max_chars:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = piece
    if current:
        lines.append(current)
    return [
        "\n".join(lines[index : index + 2])
        for index in range(0, len(lines), 2)
    ]


def _shot_subtitle_chunks(shot: dict[str, Any]) -> list[str]:
    provided = shot.get("subtitle_chunks")
    if isinstance(provided, list) and any(
        isinstance(item, str) and item.strip() for item in provided
    ):
        sources = provided
    else:
        sources = [shot.get("english_subtitle", "")]

    chunks: list[str] = []
    for source in sources:
        if not isinstance(source, str):
            raise FilmAssemblyError(
                f"Subtitle text for shot {shot.get('id')} must be a string."
            )
        chunks.extend(wrap_subtitle_text(source))
    return chunks


def _escape_ass_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def _ass_time(seconds: float) -> str:
    centiseconds = max(0, int(round(seconds * 100)))
    hours, remainder = divmod(centiseconds, 360000)
    minutes, remainder = divmod(remainder, 6000)
    whole_seconds, fraction = divmod(remainder, 100)
    return f"{hours}:{minutes:02d}:{whole_seconds:02d}.{fraction:02d}"


def _ass_content(
    storyboard: dict[str, Any],
    timing: list[dict[str, Any]],
    width: int,
    height: int,
    end_card_duration_s: float,
) -> str:
    safe_width = min(width, height * 9 / 16)
    safe_area_margin = (width - safe_width) / 2 + safe_width * 0.05
    margin = max(24, int(width * 0.2), round(safe_area_margin))
    margin_v = max(30, int(height * 0.13))
    style = (
        "Style: Default,Arial,24,&H00FFFFFF,&H000000FF,&H00000000,"
        "&H70000000,0,0,0,0,100,100,0,0,1,2,0,2,"
        f"{margin},{margin},{margin_v},1"
    )
    disclosure_style = (
        "Style: Disclosure,Arial,24,&H00FFFFFF,&H000000FF,&H00000000,"
        "&H70000000,0,0,0,0,100,100,0,0,1,2,0,5,"
        f"{margin},{margin},{margin_v},1"
    )
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "",
        "[V4+ Styles]",
        "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,"
        "OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,"
        "ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,"
        "MarginR,MarginV,Encoding",
        style,
        disclosure_style,
        "",
        "[Events]",
        "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text",
    ]

    shot_start = 0.0
    for entry in timing:
        shot_id = entry["shot_id"]
        shot = next(item for item in storyboard["shots"] if item["id"] == shot_id)
        chunks = _shot_subtitle_chunks(shot)
        narration_duration = float(entry["narration_duration_s"])
        if chunks:
            weights = [max(1, len(chunk.replace("\n", " "))) for chunk in chunks]
            total_weight = sum(weights)
            consumed = 0
            for chunk, weight in zip(chunks, weights):
                start = shot_start + narration_duration * consumed / total_weight
                consumed += weight
                end = shot_start + narration_duration * consumed / total_weight
                ass_chunk = _escape_ass_text(chunk).replace("\n", r"\N")
                lines.append(
                    "Dialogue: 0,"
                    f"{_ass_time(start)},{_ass_time(end)},Default,,0,0,0,,"
                    f"{ass_chunk}"
                )
        shot_start += float(entry["shot_duration_needed_s"])

    disclosure = storyboard.get("export", {}).get("end_card", {}).get("ai_disclosure")
    if not isinstance(disclosure, str) or not disclosure.strip():
        raise FilmAssemblyError("Storyboard end-card AI disclosure text is missing.")
    disclosure_lines = [
        line
        for chunk in wrap_subtitle_text(disclosure, SUBTITLE_MAX_CHARS)
        for line in chunk.splitlines()
    ]
    disclosure_text = r"\N".join(_escape_ass_text(line) for line in disclosure_lines)
    lines.append(
        "Dialogue: 0,"
        f"{_ass_time(shot_start)},{_ass_time(shot_start + end_card_duration_s)},"
        f"Disclosure,,0,0,0,,{disclosure_text}"
    )
    return "\n".join(lines) + "\n"


def _filter_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")


def build_audio_filter(
    timing: list[dict[str, Any]],
    music_index: int | None,
    total_shot_duration_s: float,
    end_card_duration_s: float,
    narration_start_index: int = 0,
) -> str:
    if not timing:
        raise ValueError("Audio assembly requires at least one shot.")
    full_duration = total_shot_duration_s + end_card_duration_s
    filters: list[str] = []
    voice_labels: list[str] = []
    for index, entry in enumerate(timing):
        label = f"voice{index}"
        voice_labels.append(f"[{label}]")
        narration_duration = float(entry["narration_duration_s"])
        shot_duration = float(entry["shot_duration_needed_s"])
        air = shot_duration - narration_duration
        if air < 0:
            raise ValueError(
                f"Shot {entry['shot_id']} duration is shorter than its narration."
            )
        pad = f"apad=pad_dur={air:.6f}," if air > 0 else ""
        filters.append(
            f"[{narration_start_index + index}:a]aresample=48000,"
            "aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"loudnorm=I={VOICE_TARGET_LUFS}:TP=-1:LRA=11,"
            f"{pad}atrim=duration={shot_duration:.6f},"
            f"asetpts=PTS-STARTPTS[{label}]"
        )

    filters.append(
        "".join(voice_labels)
        + f"concat=n={len(timing)}:v=0:a=1[voice]"
    )
    filters.append(
        f"[voice]apad=pad_dur={end_card_duration_s:.6f},"
        f"atrim=duration={full_duration:.6f},"
        + (
            "asplit=2[voice_sc][voice_mix]"
            if music_index is not None
            else "asetpts=PTS-STARTPTS[voice_mix]"
        )
    )
    if music_index is None:
        filters.append(
            "[voice_mix]loudnorm="
            f"I={FINAL_TARGET_LUFS}:TP={FINAL_TRUE_PEAK_DB}:LRA=11[aout]"
        )
        return ";".join(filters)

    filters.append(
        f"[{music_index}:a]aresample=48000,"
        "aformat=sample_fmts=fltp:channel_layouts=stereo,"
        f"loudnorm=I={VOICE_TARGET_LUFS}:TP=-1:LRA=11,"
        "volume=0.25,"
        f"atrim=duration={full_duration:.6f},"
        "asetpts=PTS-STARTPTS[bed]"
    )
    filters.append(
        "[bed][voice_sc]sidechaincompress="
        f"threshold={SIDECHAIN_THRESHOLD}:ratio={SIDECHAIN_RATIO}:"
        f"attack={SIDECHAIN_ATTACK_MS}:release={SIDECHAIN_RELEASE_MS}[ducked]"
    )
    filters.append(
        "[voice_mix][ducked]amix=inputs=2:duration=first:dropout_transition=0,"
        f"loudnorm=I={FINAL_TARGET_LUFS}:TP={FINAL_TRUE_PEAK_DB}:LRA=11[aout]"
    )
    return ";".join(filters)


def _build_video_filter(
    clip_count: int,
    card_input_index: int,
    width: int,
    height: int,
    fps: int,
    subtitles_path: Path,
    end_card_duration_s: float,
) -> str:
    filters = [
        f"[{index}:v]setpts=PTS-STARTPTS[v{index}]"
        for index in range(clip_count)
    ]
    clip_labels = "".join(f"[v{index}]" for index in range(clip_count))
    filters.append(
        f"{clip_labels}concat=n={clip_count}:v=1:a=0[shots]"
    )
    filters.append(
        f"[{card_input_index}:v]trim=duration={end_card_duration_s:.6f},"
        "setpts=PTS-STARTPTS[card]"
    )
    filters.append("[shots][card]concat=n=2:v=1:a=0[full]")
    subtitle_filter = (
        f"subtitles=filename='{_filter_path(subtitles_path)}':"
        f"charenc=UTF-8:original_size={width}x{height}"
    )
    filters.append(
        f"[full]{subtitle_filter},fps={fps},format=yuv420p[vout]"
    )
    return ";".join(filters)


def _assembly_key(
    storyboard: dict[str, Any],
    timing: list[dict[str, Any]],
    clips: list[ShotClip],
    narration_paths: list[Path],
    music_path: Path | None,
    aspect: str,
    end_card_duration_s: float,
) -> str:
    payload = {
        "storyboard": storyboard,
        "timing": timing,
        "aspect": aspect,
        "fps": FPS,
        "end_card_duration_s": end_card_duration_s,
        "clips": [
            {"shot_id": clip.shot_id, "sha256": sha256_file(clip.path)}
            for clip in clips
        ],
        "narration": [sha256_file(path) for path in narration_paths],
        "music_sha256": sha256_file(music_path) if music_path is not None else None,
        "audio_settings": {
            "voice_target_lufs": VOICE_TARGET_LUFS,
            "sidechain_threshold": SIDECHAIN_THRESHOLD,
            "sidechain_ratio": SIDECHAIN_RATIO,
            "sidechain_attack_ms": SIDECHAIN_ATTACK_MS,
            "sidechain_release_ms": SIDECHAIN_RELEASE_MS,
            "final_target_lufs": FINAL_TARGET_LUFS,
            "final_true_peak_db": FINAL_TRUE_PEAK_DB,
        },
    }
    return hashlib.sha256(
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


def _write_metadata(path: Path, cache_key: str) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps({"cache_key": cache_key}, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def _probe_duration(path: Path, ffprobe: str, log_path: Path | None) -> float:
    result = run_command(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        stage="assembly.measure_duration",
        log_path=log_path,
    )
    try:
        duration = float(result.stdout.strip())
    except ValueError as exc:
        raise FilmAssemblyError(
            f"ffprobe returned an invalid duration for {path}: {result.stdout.strip()!r}"
        ) from exc
    if not math.isfinite(duration) or duration <= 0:
        raise FilmAssemblyError(f"ffprobe returned a non-positive duration for {path}.")
    return duration


def _measure_loudness(
    path: Path,
    ffmpeg: str,
    log_path: Path | None,
) -> tuple[float, float]:
    result = run_command(
        [
            ffmpeg,
            "-hide_banner",
            "-nostats",
            "-loglevel",
            "info",
            "-i",
            str(path),
            "-vn",
            "-af",
            "ebur128=peak=true:framelog=quiet",
            "-f",
            "null",
            "-",
        ],
        stage="assembly.measure_loudness",
        log_path=log_path,
    )
    report = "\n".join((result.stderr, result.stdout))
    integrated = re.findall(r"\bI:\s*(-?\d+(?:\.\d+)?)\s*LUFS", report)
    true_peak = re.findall(r"\bPeak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", report)
    if not integrated or not true_peak:
        raise FilmAssemblyError(
            f"FFmpeg did not report integrated loudness and true peak for {path}."
        )
    return float(integrated[-1]), float(true_peak[-1])


def render_export(
    storyboard: dict[str, Any],
    timing: list[dict[str, Any]],
    clips: list[ShotClip],
    narration_paths: list[Path],
    music_path: Path | None,
    aspect: str,
    *,
    outputs_dir: Path = OUTPUTS_DIR,
    ffmpeg: str,
    ffprobe: str,
    force: bool = False,
    log_path: Path | None = None,
) -> RenderMetrics:
    if aspect not in {"vertical", "horizontal"}:
        raise FilmAssemblyError(f"Unknown export aspect: {aspect}")
    if len(clips) != len(timing) or len(narration_paths) != len(timing):
        raise FilmAssemblyError("Shot, timing, and narration counts must match.")
    ordered_clips = sorted(clips, key=lambda clip: [e["shot_id"] for e in timing].index(clip.shot_id))
    if [clip.shot_id for clip in ordered_clips] != [entry["shot_id"] for entry in timing]:
        raise FilmAssemblyError("Shot clips do not match timing order and IDs.")
    if not all(path.is_file() for path in narration_paths):
        missing = [str(path) for path in narration_paths if not path.is_file()]
        raise FilmAssemblyError("Missing narration audio: " + ", ".join(missing))
    if music_path is not None and not music_path.is_file():
        raise FilmAssemblyError(f"Music audio not found: {music_path}")

    try:
        format_info = storyboard["export"]["formats"][aspect]
        width, height = int(format_info["width"]), int(format_info["height"])
        fps = int(storyboard["export"]["fps"])
    except (KeyError, TypeError, ValueError) as exc:
        raise FilmAssemblyError(f"Storyboard export settings for {aspect} are invalid.") from exc
    if width <= 0 or height <= 0 or fps != FPS:
        raise FilmAssemblyError(f"Export dimensions must be positive and frame rate {FPS}.")

    total_shot_duration = sum(
        float(entry["shot_duration_needed_s"]) for entry in timing
    )
    end_card_duration_s = _end_card_duration_s(storyboard)
    full_duration = total_shot_duration + end_card_duration_s
    subtitles_dir = outputs_dir / "subtitles"
    subtitles_dir.mkdir(parents=True, exist_ok=True)
    subtitles_path = subtitles_dir / f"{aspect}.ass"
    subtitles_path.write_text(
        _ass_content(
            storyboard,
            timing,
            width,
            height,
            end_card_duration_s,
        ),
        encoding="utf-8",
    )

    output_dir = outputs_dir / "final"
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / f"film_{aspect}.mp4"
    metadata_path = output.with_suffix(".json")
    cache_key = _assembly_key(
        storyboard,
        timing,
        ordered_clips,
        narration_paths,
        music_path,
        aspect,
        end_card_duration_s,
    )
    cache_hit = False
    if output.is_file() and metadata_path.is_file() and not force:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        cache_hit = metadata.get("cache_key") == cache_key

    if not cache_hit:
        temporary = output.with_name(f".{output.stem}.{cache_key[:12]}.tmp{output.suffix}")
        clip_count = len(ordered_clips)
        music_index = clip_count * 2 if music_path is not None else None
        card_index = clip_count * 2 + int(music_path is not None)
        command = [ffmpeg, "-hide_banner", "-y"]
        for clip in ordered_clips:
            command.extend(["-i", str(clip.path)])
        for path in narration_paths:
            command.extend(["-i", str(path)])
        if music_path is not None:
            command.extend(["-stream_loop", "-1", "-i", str(music_path)])
        command.extend(
            [
                "-f",
                "lavfi",
                "-t",
                f"{end_card_duration_s:.6f}",
                "-i",
                f"color=c=black:s={width}x{height}:r={fps}",
                "-filter_complex",
                _build_video_filter(
                    clip_count,
                    card_index,
                    width,
                    height,
                    fps,
                    subtitles_path,
                    end_card_duration_s,
                )
                + ";"
                + build_audio_filter(
                    timing,
                    music_index,
                    total_shot_duration,
                    end_card_duration_s,
                    narration_start_index=clip_count,
                ),
                "-map",
                "[vout]",
                "-map",
                "[aout]",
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
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-movflags",
                "+faststart",
                "-t",
                f"{full_duration:.6f}",
                str(temporary),
            ]
        )
        try:
            run_command(
                command,
                stage=f"assembly.render.{aspect}",
                output_path=output,
                log_path=log_path,
            )
            if not temporary.is_file():
                raise FilmAssemblyError(
                    f"FFmpeg completed without creating export {temporary}."
                )
            temporary.replace(output)
        except (MediaCommandError, FilmAssemblyError):
            if temporary.exists():
                temporary.unlink()
            raise
        _write_metadata(metadata_path, cache_key)

    duration_s = _probe_duration(output, ffprobe, log_path)
    integrated_lufs, true_peak_dbfs = _measure_loudness(output, ffmpeg, log_path)
    return RenderMetrics(
        aspect=aspect,
        path=output,
        duration_s=duration_s,
        integrated_lufs=integrated_lufs,
        true_peak_dbfs=true_peak_dbfs,
        end_card_duration_s=end_card_duration_s,
        cache_hit=cache_hit,
    )


def _select_music(
    storyboard: dict[str, Any],
    outputs_dir: Path,
    total_duration_s: float,
    ffmpeg: str,
) -> Path | None:
    music = storyboard.get("music", {})
    selected_path = music.get("selected_path") if isinstance(music, dict) else None
    if isinstance(music, dict) and music.get("enabled") is False:
        if selected_path is not None:
            raise FilmAssemblyError(
                "Disabled storyboard music must not set music.selected_path."
            )
        return None
    if selected_path is not None:
        if not isinstance(selected_path, str) or not selected_path.strip():
            raise FilmAssemblyError(
                "Storyboard music.selected_path must be a non-empty path or null."
            )
        configured_path = Path(selected_path)
        if not configured_path.is_absolute():
            configured_path = ROOT / configured_path
        if not configured_path.is_file():
            raise FilmAssemblyError(
                f"Storyboard-selected music file not found: {configured_path}"
            )
        return configured_path

    music_path = outputs_dir / "music" / "music.wav"
    if music_path.is_file():
        return music_path
    placeholder_path = outputs_dir / "music" / "PLACEHOLDER_low_drone.wav"
    if placeholder_path.is_file():
        return placeholder_path
    return create_placeholder_music(
        ffmpeg,
        total_duration_s,
        placeholder_path,
        stage="assembly.create_placeholder_music",
    )


def make_film(
    *,
    storyboard_path: Path = STORYBOARD_PATH,
    outputs_dir: Path = OUTPUTS_DIR,
    ffmpeg: str | None = None,
    ffprobe: str | None = None,
    force: bool = False,
    placeholders: bool = False,
    log_path: Path | None = None,
) -> list[RenderMetrics]:
    ffmpeg = ffmpeg or shutil.which("ffmpeg")
    ffprobe = ffprobe or shutil.which("ffprobe")
    if ffmpeg is None or ffprobe is None:
        missing = [name for name, value in (("ffmpeg", ffmpeg), ("ffprobe", ffprobe)) if value is None]
        raise FilmAssemblyError(
            "Missing required media tool(s): "
            + ", ".join(missing)
            + ". Install FFmpeg and add its bin folder to PATH."
        )

    try:
        storyboard = json.loads(storyboard_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FilmAssemblyError(f"Could not read storyboard {storyboard_path}: {exc}") from exc
    shots = storyboard.get("shots")
    if not isinstance(shots, list) or not shots:
        raise FilmAssemblyError("Storyboard must contain at least one shot.")
    shot_ids = [shot.get("id") for shot in shots if isinstance(shot, dict)]
    if len(shot_ids) != len(shots) or any(not isinstance(shot_id, str) for shot_id in shot_ids):
        raise FilmAssemblyError("Every storyboard shot must have a string ID.")

    timing = load_timing(outputs_dir / "timing.json", shot_ids)
    total_shot_duration = sum(
        float(entry["shot_duration_needed_s"]) for entry in timing
    )
    end_card_duration_s = _end_card_duration_s(storyboard)
    clips = build_shots(
        storyboard,
        outputs_dir=outputs_dir,
        timing_path=outputs_dir / "timing.json",
        ffmpeg=ffmpeg,
        force=force,
        placeholders=placeholders,
        log_path=log_path,
    )
    music_path = _select_music(
        storyboard,
        outputs_dir,
        total_shot_duration + end_card_duration_s,
        ffmpeg,
    )

    narration_paths = [
        outputs_dir / "narration" / f"{shot_id}.wav" for shot_id in shot_ids
    ]
    missing = [path for path in narration_paths if not path.is_file()]
    if missing:
        raise FilmAssemblyError(
            "Missing narration audio: " + ", ".join(str(path) for path in missing)
        )

    results: list[RenderMetrics] = []
    for aspect in ("vertical", "horizontal"):
        aspect_clips = [clip for clip in clips if clip.aspect == aspect]
        results.append(
            render_export(
                storyboard,
                timing,
                aspect_clips,
                narration_paths,
                music_path,
                aspect,
                outputs_dir=outputs_dir,
                ffmpeg=ffmpeg,
                ffprobe=ffprobe,
                force=force,
                log_path=log_path,
            )
        )
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build both subtitled film exports from cached shot clips"
    )
    parser.add_argument(
        "--placeholders",
        action="store_true",
        help="Use local placeholder frames for every shot in this preview",
    )
    parser.add_argument("--force", action="store_true", help="Ignore all render caches")
    args = parser.parse_args(argv)
    try:
        metrics = make_film(force=args.force, placeholders=args.placeholders)
    except (
        OSError,
        ValueError,
        KeyError,
        json.JSONDecodeError,
        ShotPipelineError,
        MediaCommandError,
        FilmAssemblyError,
    ) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(f"End card duration: {metrics[0].end_card_duration_s:.3f}s")
    for result in metrics:
        cache_state = "cache hit" if result.cache_hit else "rendered"
        print(
            f"{result.aspect.title()} ({cache_state}): {result.path}\n"
            f"  measured duration: {result.duration_s:.3f}s\n"
            f"  integrated loudness: {result.integrated_lufs:.1f} LUFS\n"
            f"  true peak: {result.true_peak_dbfs:.1f} dBFS"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
