import math
import re
import shutil
import struct
import subprocess
import wave

import pytest

from pipeline.radio_cut import (
    AIR_SECONDS,
    RadioCutError,
    _filter_complex,
    build_radio_cut,
    create_timing,
    probe_duration,
    validate_mix_duration,
    write_placeholder_music,
)


def test_create_timing_uses_probed_duration_and_air(tmp_path):
    for shot_id in ("S01", "S02"):
        (tmp_path / f"{shot_id}.wav").write_bytes(b"placeholder")
    shots = [{"id": "S01"}, {"id": "S02"}]

    timing, total = create_timing(
        shots,
        tmp_path,
        lambda path: {"S01.wav": 7.61, "S02.wav": 8.25}[path.name],
    )

    assert timing == [
        {
            "shot_id": "S01",
            "narration_duration_s": 7.61,
            "shot_duration_needed_s": 7.61 + AIR_SECONDS,
        },
        {
            "shot_id": "S02",
            "narration_duration_s": 8.25,
            "shot_duration_needed_s": 8.25 + AIR_SECONDS,
        },
    ]
    assert total == pytest.approx(7.61 + 8.25 + 2 * AIR_SECONDS)


def test_create_timing_fails_for_missing_narration(tmp_path):
    with pytest.raises(RadioCutError, match="Narration audio not found"):
        create_timing([{"id": "S01"}], tmp_path, lambda _: 1.0)


def test_filter_complex_includes_ducking_and_loudness_settings():
    timing = [
        {"shot_id": "S01", "narration_duration_s": 1.0, "shot_duration_needed_s": 1.7},
        {"shot_id": "S02", "narration_duration_s": 2.0, "shot_duration_needed_s": 2.7},
    ]

    filter_graph = _filter_complex(timing, music_index=2, total=4.4)

    assert "sidechaincompress=threshold=0.02:ratio=6:attack=300:release=1500" in filter_graph
    assert "loudnorm=I=-14:TP=-1" in filter_graph
    assert "concat=n=2" in filter_graph
    assert "[voice]asplit=2[voice_sc][voice_mix]" in filter_graph


def test_validate_mix_duration_rejects_output_shorter_than_narration():
    with pytest.raises(RadioCutError, match="shorter than total narration duration"):
        validate_mix_duration(actual_duration=7.61, narration_duration=73.03)


def test_placeholder_music_peak_is_not_below_minus_50_dbfs(tmp_path, monkeypatch):
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        pytest.skip("ffmpeg is required to generate and measure placeholder music")
    monkeypatch.setattr(
        "pipeline.radio_cut.PLACEHOLDER_MUSIC_PATH",
        tmp_path / "PLACEHOLDER_low_drone.wav",
    )

    music_path = write_placeholder_music(ffmpeg, duration=2.0)
    result = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-i",
            str(music_path),
            "-af",
            "volumedetect",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    match = re.search(r"max_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", result.stderr)
    assert match is not None, result.stderr
    assert float(match.group(1)) >= -50.0


def _write_tone(path, duration, frequency):
    sample_rate = 24000
    frame_count = int(duration * sample_rate)
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(sample_rate)
        samples = (
            struct.pack(
                "<h",
                int(8000 * math.sin(2 * math.pi * frequency * frame / sample_rate)),
            )
            for frame in range(frame_count)
        )
        audio.writeframes(b"".join(samples))


def test_build_radio_cut_preserves_all_narration_duration(tmp_path):
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if ffmpeg is None or ffprobe is None:
        pytest.skip("ffmpeg and ffprobe are required for the radio-cut integration test")

    shots = [{"id": f"S{index:02d}"} for index in range(1, 4)]
    narration_durations = (0.25, 0.35, 0.45)
    narration_paths = []
    for index, (shot, duration) in enumerate(zip(shots, narration_durations), start=1):
        path = tmp_path / f"{shot['id']}.wav"
        _write_tone(path, duration, 300 + index * 100)
        narration_paths.append(path)

    timing, total = create_timing(
        shots,
        tmp_path,
        lambda path: probe_duration(path, ffprobe),
    )
    narration_duration = sum(item["narration_duration_s"] for item in timing)
    music_path = tmp_path / "music.wav"
    _write_tone(music_path, total, 55)
    output_path = tmp_path / "radio_cut.mp3"

    build_radio_cut(
        ffmpeg,
        narration_paths,
        music_path,
        timing,
        total,
        output_path=output_path,
    )
    actual_duration = probe_duration(output_path, ffprobe)

    validate_mix_duration(actual_duration, narration_duration)
    assert actual_duration == pytest.approx(total, abs=0.15)
