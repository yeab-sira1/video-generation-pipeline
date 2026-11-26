from heritage_pipeline.core.cache import CacheManager
from heritage_pipeline.stages import keyframes, motion
from heritage_pipeline.providers.mock import MockProvider
import pytest


def test_selective_shot_regeneration(storyboard, tmp_path):
    cache = CacheManager(tmp_path / "manifest.json")
    keyframes.run(
        storyboard, tmp_path / "outputs", cache, MockProvider(),
        dry_run=False, shot_id="S2",
    )
    result = motion.run(
        storyboard, tmp_path / "outputs", cache, MockProvider(),
        dry_run=False, shot_id="S2",
    )
    assert [item[0] for item in result] == ["S2"]
    assert "motion:S1" not in cache.entries


def test_motion_requires_current_keyframe(storyboard, tmp_path):
    cache = CacheManager(tmp_path / "manifest.json")
    with pytest.raises(RuntimeError, match="requires a current generated keyframe"):
        motion.run(
            storyboard, tmp_path / "outputs", cache, MockProvider(),
            dry_run=False, shot_id="S2",
        )


def test_motion_rejects_stale_keyframe_after_prompt_change(storyboard, tmp_path):
    cache = CacheManager(tmp_path / "manifest.json")
    keyframes.run(
        storyboard, tmp_path / "outputs", cache, MockProvider(),
        dry_run=False, shot_id="S2",
    )
    storyboard["shots"][1]["image_prompt"] += " changed"
    with pytest.raises(RuntimeError, match="Run the keyframes stage"):
        motion.run(
            storyboard, tmp_path / "outputs", cache, MockProvider(),
            dry_run=False, shot_id="S2",
        )
