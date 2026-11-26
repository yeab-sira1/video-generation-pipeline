import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable


ROOT = Path(__file__).resolve().parents[1]
STORYBOARD_PATH = ROOT / "storyboard.json"
NARRATION_DIR = ROOT / "outputs" / "narration"
OUTPUT_DIR = ROOT / "outputs"
MUSIC_PATH = OUTPUT_DIR / "music" / "music.wav"
PLACEHOLDER_MUSIC_PATH = OUTPUT_DIR / "music" / "PLACEHOLDER_low_drone.wav"
RADIO_CUT_PATH = OUTPUT_DIR / "radio_cut.mp3"
TIMING_PATH = OUTPUT_DIR / "timing.json"
AIR_SECONDS = 0.7
MIN_RUNTIME_SECONDS = 60
MAX_RUNTIME_SECONDS = 90
DURATION_TOLERANCE_SECONDS = 0.1


class RadioCutError(RuntimeError):
    pass


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    print(f"Running command argv: {command!r}", file=sys.stderr)
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip() or "no command output"
        raise RadioCutError(f"Command failed ({result.returncode}): {detail}")
    return result


def validate_mix_duration(actual_duration: float, narration_duration: float) -> None:
    if actual_duration + DURATION_TOLERANCE_SECONDS < narration_duration:
        raise RadioCutError(
            f"Radio cut duration {actual_duration:.3f}s is shorter than total "
            f"narration duration {narration_duration:.3f}s"
        )


def probe_duration(path: Path, ffprobe: str) -> float:
    result = _run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
    )
    try:
        duration = float(result.stdout.strip())
    except ValueError as exc:
        raise RadioCutError(
            f"ffprobe returned an invalid duration for {path}: {result.stdout.strip()!r}"
        ) from exc
    if duration <= 0:
        raise RadioCutError(f"ffprobe returned a non-positive duration for {path}")
    return duration


def create_timing(
    shots: list[dict[str, Any]],
    narration_dir: Path,
    probe: Callable[[Path], float],
) -> tuple[list[dict[str, Any]], float]:
    timing: list[dict[str, Any]] = []
    total = 0.0
    for shot in shots:
        shot_id = shot.get("id")
        if not isinstance(shot_id, str) or not shot_id:
            raise RadioCutError("Each storyboard shot must have a non-empty id")
        audio_path = narration_dir / f"{shot_id}.wav"
        if not audio_path.is_file():
            raise RadioCutError(f"Narration audio not found: {audio_path}")
        narration_duration = probe(audio_path)
        needed_duration = narration_duration + AIR_SECONDS
        timing.append(
            {
                "shot_id": shot_id,
                "narration_duration_s": round(narration_duration, 6),
                "shot_duration_needed_s": round(needed_duration, 6),
            }
        )
        total += needed_duration
    return timing, total


def write_placeholder_music(ffmpeg: str, duration: float) -> Path:
    PLACEHOLDER_MUSIC_PATH.parent.mkdir(parents=True, exist_ok=True)
    command = [ffmpeg, "-y"]
    for frequency in (55, 73, 110):
        command.extend(
            [
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency={frequency}:sample_rate=48000:duration={duration:.6f}",
            ]
        )
    command.extend(
        [
            "-filter_complex",
            "[0:a][1:a][2:a]amix=inputs=3:normalize=0,volume=0.1,lowpass=f=160[out]",
            "-map",
            "[out]",
            "-c:a",
            "pcm_s16le",
            str(PLACEHOLDER_MUSIC_PATH),
        ]
    )
    _run(command)
    return PLACEHOLDER_MUSIC_PATH


def _filter_complex(timing: list[dict[str, Any]], music_index: int, total: float) -> str:
    filters: list[str] = []
    voice_labels: list[str] = []
    for index, item in enumerate(timing):
        label = f"voice{index}"
        voice_labels.append(f"[{label}]")
        slot = item["shot_duration_needed_s"]
        filters.append(
            f"[{index}:a]aresample=48000,"
            "aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"apad=pad_dur={AIR_SECONDS},atrim=duration={slot:.6f}[{label}]"
        )

    filters.append(
        "".join(voice_labels)
        + f"concat=n={len(timing)}:v=0:a=1[voice]"
    )
    filters.append("[voice]asplit=2[voice_sc][voice_mix]")
    filters.append(
        f"[{music_index}:a]aresample=48000,"
        "aformat=sample_fmts=fltp:channel_layouts=stereo,"
        f"atrim=duration={total:.6f}[bed]"
    )
    filters.append(
        "[bed][voice_sc]sidechaincompress="
        "threshold=0.02:ratio=6:attack=300:release=1500[ducked]"
    )
    filters.append(
        "[voice_mix][ducked]amix=inputs=2:duration=first:dropout_transition=0,"
        "loudnorm=I=-14:TP=-1:LRA=11[out]"
    )
    return ";".join(filters)


def build_radio_cut(
    ffmpeg: str,
    narration_paths: list[Path],
    music_path: Path,
    timing: list[dict[str, Any]],
    total: float,
    output_path: Path = RADIO_CUT_PATH,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    command = [ffmpeg, "-y"]
    for path in narration_paths:
        command.extend(["-i", str(path)])
    command.extend(["-stream_loop", "-1", "-i", str(music_path)])
    command.extend(
        [
            "-filter_complex",
            _filter_complex(timing, len(narration_paths), total),
            "-map",
            "[out]",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "192k",
            str(output_path),
        ]
    )
    _run(command)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build a narration radio cut")
    parser.add_argument("--music", type=Path, help="Optional existing music audio file")
    args = parser.parse_args(argv)

    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    missing = [
        tool
        for tool, found in (("ffmpeg", ffmpeg), ("ffprobe", ffprobe))
        if found is None
    ]
    if missing:
        print(
            "Missing required media tool(s): "
            + ", ".join(missing)
            + ". Install a Windows build linked from "
            "https://ffmpeg.org/download.html#build-windows, add its bin folder "
            "to PATH, and reopen the terminal.",
            file=sys.stderr,
        )
        return 1

    try:
        storyboard = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
        shots = storyboard["shots"]
        narration_paths = [NARRATION_DIR / f"{shot['id']}.wav" for shot in shots]
        timing, total = create_timing(
            shots, NARRATION_DIR, lambda path: probe_duration(path, ffprobe)
        )
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        TIMING_PATH.write_text(
            json.dumps(
                {
                    "shots": timing,
                    "total_duration_s": round(total, 6),
                    "air_between_shots_s": AIR_SECONDS,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        if total < MIN_RUNTIME_SECONDS or total > MAX_RUNTIME_SECONDS:
            print(
                f"Warning: radio cut duration {total:.3f}s is outside "
                f"{MIN_RUNTIME_SECONDS}-{MAX_RUNTIME_SECONDS}s. "
                "Narration files were not edited."
            )

        music_path = args.music or MUSIC_PATH
        if not music_path.is_file():
            if args.music:
                raise RadioCutError(f"Requested music file not found: {music_path}")
            music_path = write_placeholder_music(ffmpeg, total)

        build_radio_cut(ffmpeg, narration_paths, music_path, timing, total)
        actual_duration = probe_duration(RADIO_CUT_PATH, ffprobe)
        narration_duration = sum(item["narration_duration_s"] for item in timing)
        validate_mix_duration(actual_duration, narration_duration)
        print(f"Timing written: {TIMING_PATH.relative_to(ROOT)}")
        print(f"Radio cut written: {RADIO_CUT_PATH.relative_to(ROOT)}")
        print(f"Total duration: {actual_duration:.3f}s")
        if actual_duration < MIN_RUNTIME_SECONDS or actual_duration > MAX_RUNTIME_SECONDS:
            print(
                f"Warning: final duration is outside {MIN_RUNTIME_SECONDS}-"
                f"{MAX_RUNTIME_SECONDS}s. Narration files were not edited."
            )
    except (OSError, KeyError, json.JSONDecodeError, RadioCutError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
