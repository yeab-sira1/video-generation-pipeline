from pathlib import Path

import copy
import subprocess
from pathlib import Path

import pytest

from heritage_pipeline.core.cache import CacheManager
from heritage_pipeline.stages import assembly
from heritage_pipeline.stages.assembly import build_ffmpeg_args


def test_vertical_export_args(storyboard, tmp_path):
    shots = [tmp_path / f"{shot['id']}.mp4" for shot in storyboard["shots"]]
    music = tmp_path / "score.wav"
    output = tmp_path / "vertical.mp4"
    args = build_ffmpeg_args(
        storyboard, shots, music, output, "vertical"
    )
    assert "1080:1920" in " ".join(args)
    assert "-c:v" in args
    assert "libx264" in args
    assert "-c:a" in args
    assert "aac" in args
    assert str(output) == args[-1]


def test_horizontal_export_args(storyboard, tmp_path):
    shots = [tmp_path / f"{shot['id']}.mp4" for shot in storyboard["shots"]]
    args = build_ffmpeg_args(
        storyboard,
        shots,
        tmp_path / "score.wav",
        tmp_path / "horizontal.mp4",
        "horizontal",
    )
    assert "1920:1080" in " ".join(args)


def disable_unimplemented_outputs(storyboard):
    result = copy.deepcopy(storyboard)
    for shot in result["shots"]:
        shot["narration"] = ""
    result["export"]["subtitles"]["enabled"] = False
    result["export"]["end_card"] = {"duration_s": 0, "ai_disclosure": ""}
    return result


def create_inputs(storyboard, outputs):
    for shot in storyboard["shots"]:
        for folder, suffix in (("shots", "mp4"), ("narration", "wav")):
            path = outputs / folder / f"{shot['id']}.{suffix}"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"fixture, not media")
    music = outputs / "music" / "score.wav"
    music.parent.mkdir(parents=True, exist_ok=True)
    music.write_bytes(b"fixture, not media")


def test_missing_inputs_report_paths_before_ffmpeg_check(storyboard, tmp_path, monkeypatch):
    monkeypatch.setattr(assembly, "ffmpeg_exists", lambda: False)
    with pytest.raises(RuntimeError, match="Assembly requires generated assets") as exc:
        assembly.run(
            storyboard,
            tmp_path / "outputs",
            CacheManager(tmp_path / "cache.json"),
            dry_run=False,
        )
    assert "S1.mp4" in str(exc.value)
    assert "score.wav" in str(exc.value)


def test_default_storyboard_fails_instead_of_omitting_requested_elements(
    storyboard, tmp_path, monkeypatch
):
    outputs = tmp_path / "outputs"
    create_inputs(storyboard, outputs)
    monkeypatch.setattr(assembly, "ffmpeg_exists", lambda: True)
    with pytest.raises(RuntimeError, match="narration mixing.*subtitle rendering.*end-card"):
        assembly.run(
            storyboard, outputs, CacheManager(outputs / "cache.json"), dry_run=False
        )
    assert not list((outputs / "final").glob("*.mp4"))


def test_assembly_invokes_ffmpeg_with_safe_argument_list(
    storyboard, tmp_path, monkeypatch
):
    minimal = disable_unimplemented_outputs(storyboard)
    outputs = tmp_path / "outputs"
    create_inputs(minimal, outputs)
    monkeypatch.setattr(assembly, "ffmpeg_exists", lambda: True)
    commands = []

    def fake_run(args, **kwargs):
        assert isinstance(args, list)
        assert kwargs["check"] is True
        assert kwargs["capture_output"] is True
        commands.append(args)
        Path(args[-1]).write_bytes(b"mocked ffmpeg output")

    monkeypatch.setattr(assembly.subprocess, "run", fake_run)
    results = assembly.run(
        minimal, outputs, CacheManager(outputs / "cache.json"), dry_run=False
    )
    assert results == [("vertical", "miss"), ("horizontal", "miss")]
    assert "1080:1920" in " ".join(commands[0])
    assert "1920:1080" in " ".join(commands[1])
    assert (outputs / "final" / "heritage-short-vertical.mp4").is_file()
    assert (outputs / "final" / "heritage-short-horizontal.mp4").is_file()


def test_ffmpeg_failure_has_useful_diagnostic(storyboard, tmp_path, monkeypatch):
    minimal = disable_unimplemented_outputs(storyboard)
    outputs = tmp_path / "outputs"
    create_inputs(minimal, outputs)
    monkeypatch.setattr(assembly, "ffmpeg_exists", lambda: True)

    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args[0], stderr=b"invalid fixture input")

    monkeypatch.setattr(assembly.subprocess, "run", fail)
    with pytest.raises(RuntimeError, match="FFmpeg assembly failed: invalid fixture input"):
        assembly.run(
            minimal, outputs, CacheManager(outputs / "cache.json"), dry_run=False
        )


def test_unknown_aspect_and_wrong_clip_count_rejected(storyboard, tmp_path):
    shot_paths = [tmp_path / "one.mp4"]
    with pytest.raises(ValueError, match="Unknown export aspect"):
        build_ffmpeg_args(storyboard, shot_paths, tmp_path / "music.wav", tmp_path / "out.mp4", "square")
    with pytest.raises(ValueError, match="match storyboard shot count"):
        build_ffmpeg_args(storyboard, shot_paths, tmp_path / "music.wav", tmp_path / "out.mp4", "vertical")
