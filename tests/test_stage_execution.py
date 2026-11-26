from pathlib import Path

import pytest

from heritage_pipeline.core.cache import CacheManager
from heritage_pipeline.models import Storyboard
import heritage_pipeline.orchestrator as orchestrator
from heritage_pipeline.orchestrator import run_pipeline
from heritage_pipeline.providers.mock import MockProvider
from heritage_pipeline.stages import assembly, keyframes, motion, music, narration


def test_keyframes_motion_music_and_narration_execute_independently(storyboard, tmp_path):
    outputs = tmp_path / "outputs"
    cache = CacheManager(outputs / "cache.json")
    provider = MockProvider()

    assert keyframes.run(
        storyboard, outputs, cache, provider, dry_run=False, shot_id="S1"
    ) == [("S1", "miss")]
    assert motion.run(
        storyboard, outputs, cache, provider, dry_run=False, shot_id="S1"
    ) == [("S1", "miss")]
    assert music.run(storyboard, outputs, cache, provider, dry_run=False) == [
        ("music:score", "miss")
    ]
    assert narration.run(
        storyboard, outputs, cache, provider, dry_run=False, shot_id="S1"
    ) == [("S1", "miss")]

    assert (outputs / "keyframes" / "S1.png").is_file()
    assert (outputs / "shots" / "S1.mp4").is_file()
    assert (outputs / "music" / "score.wav").is_file()
    assert (outputs / "narration" / "S1.wav").is_file()


def test_full_run_executes_stages_in_dependency_order(
    storyboard, tmp_path, monkeypatch
):
    order = []

    class TrackingMock(MockProvider):
        def generate(self, parameters, target):
            order.append(target.parent.name)
            return super().generate(parameters, target)

    provider = TrackingMock()
    monkeypatch.setattr(orchestrator, "get_provider", lambda _name: provider)

    def assembly_stub(*args, **kwargs):
        order.append("assembly")
        return []

    monkeypatch.setattr(assembly, "run", assembly_stub)
    run_pipeline(
        Storyboard(storyboard),
        tmp_path / "outputs",
        tmp_path / "runs.jsonl",
        dry_run=False,
        stage="all",
        provider_names={
            "image": "mock",
            "video": "mock",
            "music": "mock",
            "narration": "mock",
        },
    )
    assert order == [
        *["keyframes"] * 6,
        *["shots"] * 6,
        "music",
        *["narration"] * 6,
        "assembly",
    ]


def test_stage_selection_does_not_initialize_unselected_provider(storyboard, tmp_path):
    result = run_pipeline(
        Storyboard(storyboard),
        tmp_path / "outputs",
        tmp_path / "runs.jsonl",
        dry_run=False,
        stage="music",
        provider_names={"music": "mock", "image": "not-configured"},
    )
    assert list(result) == ["music"]


def test_assembly_fails_clearly_when_required_inputs_are_missing(
    storyboard, tmp_path
):
    with pytest.raises(RuntimeError, match="Assembly requires generated assets") as exc:
        assembly.run(
            storyboard,
            tmp_path / "outputs",
            CacheManager(tmp_path / "cache.json"),
            dry_run=False,
        )
    assert "narration" in str(exc.value)
    assert "shots" in str(exc.value)
