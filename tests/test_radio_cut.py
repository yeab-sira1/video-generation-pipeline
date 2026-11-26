import pytest

from pipeline.radio_cut import (
    AIR_SECONDS,
    RadioCutError,
    _filter_complex,
    create_timing,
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
