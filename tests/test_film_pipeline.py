import json
import math
import shutil
import struct
import subprocess
import wave
from pathlib import Path

import pytest

from pipeline import media
from pipeline.assemble import (
    FilmAssemblyError,
    _end_card_duration_s,
    _select_music,
    build_audio_filter,
    render_export,
    wrap_subtitle_text,
)
from pipeline.shots import (
    ShotPipelineError,
    build_shots,
    direction_for_order,
    zoompan_filter,
)


def _write_ppm(path: Path, width: int = 16, height: int = 16) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        f"P6\n{width} {height}\n255\n".encode("ascii")
        + bytes((90, 120, 150)) * width * height
    )


def _write_tone(path: Path, duration: float, frequency: float) -> None:
    sample_rate = 24000
    frames = int(duration * sample_rate)
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(sample_rate)
        samples = (
            struct.pack(
                "<h",
                int(7000 * math.sin(2 * math.pi * frequency * frame / sample_rate)),
            )
            for frame in range(frames)
        )
        audio.writeframes(b"".join(samples))


def _small_storyboard() -> dict:
    return {
        "shots": [
            {
                "id": "S01",
                "english_subtitle": "A short test subtitle for the render.",
                "subtitle_chunks": [],
            }
        ],
        "export": {
            "fps": 24,
            "formats": {
                "vertical": {"width": 64, "height": 96},
                "horizontal": {"width": 96, "height": 64},
            },
            "end_card": {
                "duration_s": 4,
                "ai_disclosure": "AI-generated test disclosure.",
            },
        },
    }


def test_end_card_duration_comes_from_storyboard():
    assert _end_card_duration_s(
        {"export": {"end_card": {"duration_s": 4}}}
    ) == 4.0
    with pytest.raises(FilmAssemblyError, match="duration_s is required"):
        _end_card_duration_s({"export": {"end_card": {}}})


def test_wrap_subtitles_into_at_most_two_lines_of_40_characters():
    chunks = wrap_subtitle_text(
        "This is a deliberately long subtitle line that must wrap cleanly "
        "without exceeding forty characters."
    )

    assert len(chunks) > 1
    assert all(len(chunk.splitlines()) <= 2 for chunk in chunks)
    assert all(len(line) <= 40 for chunk in chunks for line in chunk.splitlines())


def test_motion_directions_vary_and_filter_sets_dimensions():
    directions = [direction_for_order(order) for order in range(10)]
    assert all(left != right for left, right in zip(directions, directions[1:]))
    assert "zoompan" in zoompan_filter(1080, 1920, 240, "push_in")
    assert "s=1080x1920" in zoompan_filter(1080, 1920, 240, "push_in")
    assert "min(1+on" in zoompan_filter(1080, 1920, 240, "push_in")


def test_audio_filter_has_air_ducking_and_final_normalization():
    graph = build_audio_filter(
        [
            {
                "shot_id": "S01",
                "narration_duration_s": 1.0,
                "shot_duration_needed_s": 1.7,
            }
        ],
        music_index=2,
        total_shot_duration_s=1.7,
        end_card_duration_s=4.0,
        narration_start_index=1,
    )

    assert "apad=pad_dur=0.700000" in graph
    assert "apad=pad_dur=4.000000" in graph
    assert "atrim=duration=5.700000" in graph
    assert "sidechaincompress=threshold=0.02:ratio=6:attack=300:release=1500" in graph
    assert "loudnorm=I=-14:TP=-1" in graph
    assert "duration=first" in graph


def test_audio_filter_can_render_voice_without_music():
    graph = build_audio_filter(
        [
            {
                "shot_id": "S01",
                "narration_duration_s": 1.0,
                "shot_duration_needed_s": 1.7,
            }
        ],
        music_index=None,
        total_shot_duration_s=1.7,
        end_card_duration_s=4.0,
    )

    assert "sidechaincompress" not in graph
    assert "amix=" not in graph
    assert "loudnorm=I=-14:TP=-1" in graph
    assert "apad=pad_dur=4.000000" in graph


def test_media_command_logs_success_and_failure(tmp_path, monkeypatch):
    log_path = tmp_path / "runs.jsonl"

    def successful_run(argv, **kwargs):
        return subprocess.CompletedProcess(argv, 0, stdout="ok", stderr="")

    monkeypatch.setattr(media.subprocess, "run", successful_run)
    media.run_command(["ffmpeg", "-version"], stage="test.success", log_path=log_path)

    def failed_run(argv, **kwargs):
        return subprocess.CompletedProcess(argv, 2, stdout="", stderr="bad input")

    monkeypatch.setattr(media.subprocess, "run", failed_run)
    with pytest.raises(media.MediaCommandError, match="bad input"):
        media.run_command(["ffmpeg", "-i", "bad"], stage="test.failure", log_path=log_path)

    records = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert [record["status"] for record in records] == ["ok", "error"]
    assert all(record["latency_seconds"] >= 0 for record in records)


def test_shot_clips_render_and_cache_independently(tmp_path):
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        pytest.skip("ffmpeg is required for the Ken Burns integration test")

    outputs = tmp_path / "outputs"
    keyframes = outputs / "keyframes" / "shots"
    image = keyframes / "S01.ppm"
    _write_ppm(image)
    timing_path = outputs / "timing.json"
    timing_path.parent.mkdir(parents=True, exist_ok=True)
    timing_path.write_text(
        json.dumps(
            {
                "shots": [
                    {
                        "shot_id": "S01",
                        "narration_duration_s": 0.3,
                        "shot_duration_needed_s": 0.5,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    log_path = tmp_path / "runs.jsonl"

    first = build_shots(
        _small_storyboard(),
        outputs_dir=outputs,
        timing_path=timing_path,
        keyframe_dir=keyframes,
        ffmpeg=ffmpeg,
        log_path=log_path,
    )
    second = build_shots(
        _small_storyboard(),
        outputs_dir=outputs,
        timing_path=timing_path,
        keyframe_dir=keyframes,
        ffmpeg=ffmpeg,
        log_path=log_path,
    )

    assert len(first) == 2
    assert all(result.path.is_file() for result in first)
    assert not any(result.cache_hit for result in first)
    assert all(result.cache_hit for result in second)
    records = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert len(records) == 2
    assert all(record["stage"].startswith("shots.render.") for record in records)


def test_real_only_shot_build_reports_all_missing_keyframes(tmp_path):
    outputs = tmp_path / "outputs"
    timing_path = outputs / "timing.json"
    timing_path.parent.mkdir(parents=True, exist_ok=True)
    timing_path.write_text(
        json.dumps(
            {
                "shots": [
                    {
                        "shot_id": "S01",
                        "narration_duration_s": 0.3,
                        "shot_duration_needed_s": 0.5,
                    },
                    {
                        "shot_id": "S02",
                        "narration_duration_s": 0.4,
                        "shot_duration_needed_s": 0.6,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    storyboard = _small_storyboard()
    storyboard["shots"].append({"id": "S02"})

    with pytest.raises(
        ShotPipelineError,
        match="Missing real keyframes for shots: S01, S02",
    ):
        build_shots(
            storyboard,
            outputs_dir=outputs,
            timing_path=timing_path,
            ffmpeg="ffmpeg",
        )

    assert not (outputs / "keyframes" / "placeholders").exists()


def test_music_selection_uses_storyboard_path_and_does_not_fallback(tmp_path):
    selected = tmp_path / "candidate.wav"
    selected.write_bytes(b"selected music")
    default_music = tmp_path / "outputs" / "music" / "music.wav"
    default_music.parent.mkdir(parents=True)
    default_music.write_bytes(b"default music")

    assert _select_music(
        {"music": {"selected_path": str(selected)}},
        tmp_path / "outputs",
        60.0,
        "ffmpeg",
    ) == selected

    with pytest.raises(FilmAssemblyError, match="Storyboard-selected music file not found"):
        _select_music(
            {"music": {"selected_path": str(tmp_path / "missing.wav")}},
            tmp_path / "outputs",
            60.0,
            "ffmpeg",
        )


def test_disabled_music_does_not_fall_back_to_existing_music(tmp_path):
    outputs = tmp_path / "outputs"
    music_dir = outputs / "music"
    music_dir.mkdir(parents=True)
    (music_dir / "music.wav").write_bytes(b"music")
    (music_dir / "PLACEHOLDER_low_drone.wav").write_bytes(b"placeholder")

    assert _select_music(
        {"music": {"enabled": False, "selected_path": None}},
        outputs,
        60.0,
        "ffmpeg",
    ) is None


@pytest.mark.parametrize("music_enabled", [True, False])
def test_temporary_export_has_subtitles_end_card_and_measured_duration(
    tmp_path, music_enabled
):
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if ffmpeg is None or ffprobe is None:
        pytest.skip("ffmpeg and ffprobe are required for the assembly integration test")

    outputs = tmp_path / "outputs"
    keyframes = outputs / "keyframes" / "shots"
    _write_ppm(keyframes / "S01.ppm")
    timing = [
        {
            "shot_id": "S01",
            "narration_duration_s": 0.25,
            "shot_duration_needed_s": 0.5,
        }
    ]
    (outputs / "timing.json").parent.mkdir(parents=True, exist_ok=True)
    (outputs / "timing.json").write_text(
        json.dumps({"shots": timing}),
        encoding="utf-8",
    )
    log_path = tmp_path / "runs.jsonl"
    clips = build_shots(
        _small_storyboard(),
        outputs_dir=outputs,
        timing_path=outputs / "timing.json",
        keyframe_dir=keyframes,
        ffmpeg=ffmpeg,
        log_path=log_path,
    )
    clip = next(item for item in clips if item.aspect == "vertical")

    narration_path = outputs / "narration" / "S01.wav"
    narration_path.parent.mkdir(parents=True, exist_ok=True)
    _write_tone(narration_path, 0.25, 440)
    music_path = None
    if music_enabled:
        music_path = outputs / "music" / "music.wav"
        music_path.parent.mkdir(parents=True, exist_ok=True)
        _write_tone(music_path, 4.0, 110)

    metrics = render_export(
        _small_storyboard(),
        timing,
        [clip],
        [narration_path],
        music_path,
        "vertical",
        outputs_dir=outputs,
        ffmpeg=ffmpeg,
        ffprobe=ffprobe,
        log_path=log_path,
    )

    assert metrics.path.is_file()
    assert metrics.duration_s == pytest.approx(4.5, abs=0.15)
    assert metrics.end_card_duration_s == 4.0
    assert math.isfinite(metrics.integrated_lufs)
    assert math.isfinite(metrics.true_peak_dbfs)
    subtitle_file = outputs / "subtitles" / "vertical.ass"
    subtitle_text = subtitle_file.read_text(encoding="utf-8")
    assert "A short test subtitle" in subtitle_text
    assert "AI-generated test disclosure" in subtitle_text
    records = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert any(record["stage"] == "assembly.render.vertical" for record in records)
    assert any(record["stage"] == "assembly.measure_duration" for record in records)
    assert any(record["stage"] == "assembly.measure_loudness" for record in records)
