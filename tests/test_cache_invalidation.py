import copy

import pytest

from heritage_pipeline.core.cache import CacheManager
from heritage_pipeline.core.hashing import stable_hash
from heritage_pipeline.models import Storyboard
from heritage_pipeline.orchestrator import expected_asset_keys, run_pipeline
from heritage_pipeline.providers.mock import MockProvider
from heritage_pipeline.stages import assembly, keyframes, motion, music, narration


def prime_cache(storyboard, root):
    outputs = root / "outputs"
    cache = CacheManager(outputs / "cache" / "manifest.json")
    provider = MockProvider()
    keyframes.run(storyboard, outputs, cache, provider, False)
    motion.run(
        storyboard, outputs, cache, provider, False, keyframe_provider=provider
    )
    music.run(storyboard, outputs, cache, provider, False)
    narration.run(storyboard, outputs, cache, provider, False)
    expected = expected_asset_keys(
        Storyboard(storyboard),
        {name: provider for name in ("keyframes", "motion", "music", "narration")},
    )
    key = assembly.cache_key(storyboard, expected)
    for aspect in ("vertical", "horizontal"):
        target = outputs / "final" / f"heritage-short-{aspect}.mp4"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"fixture only")
        cache.record(f"assembly:{aspect}", key, target)
    return outputs


def plan(storyboard, outputs):
    return run_pipeline(
        Storyboard(storyboard),
        outputs,
        outputs.parent / "runs.jsonl",
        dry_run=True,
        stage="all",
        provider_names={
            "image": "mock",
            "video": "mock",
            "music": "mock",
            "narration": "mock",
        },
    )


def assert_hits_except(results, expected_misses):
    for stage, items in results.items():
        misses = {asset for asset, status in items if status == "miss"}
        assert misses == expected_misses.get(stage, set())


def test_unchanged_storyboard_is_all_cache_hits(storyboard, tmp_path):
    outputs = prime_cache(storyboard, tmp_path)
    results = plan(storyboard, outputs)
    assert_hits_except(results, {})


def test_image_prompt_invalidates_only_shot_keyframe_motion_and_assembly(storyboard, tmp_path):
    outputs = prime_cache(storyboard, tmp_path)
    changed = copy.deepcopy(storyboard)
    changed["shots"][1]["image_prompt"] += " changed"
    results = plan(changed, outputs)
    assert_hits_except(results, {
        "keyframes": {"S2"},
        "motion": {"S2"},
        "assembly": {"vertical", "horizontal"},
    })


def test_motion_prompt_invalidates_only_motion_and_assembly(storyboard, tmp_path):
    outputs = prime_cache(storyboard, tmp_path)
    changed = copy.deepcopy(storyboard)
    changed["shots"][1]["motion_prompt"] += " changed"
    results = plan(changed, outputs)
    assert_hits_except(results, {
        "motion": {"S2"},
        "assembly": {"vertical", "horizontal"},
    })


def test_narration_invalidates_narration_and_assembly_not_subtitle_cache(storyboard, tmp_path):
    outputs = prime_cache(storyboard, tmp_path)
    changed = copy.deepcopy(storyboard)
    changed["shots"][1]["narration"] += " changed"
    results = plan(changed, outputs)
    assert_hits_except(results, {
        "narration": {"S2"},
        "assembly": {"vertical", "horizontal"},
    })


def test_music_prompt_invalidates_music_and_assembly(storyboard, tmp_path):
    outputs = prime_cache(storyboard, tmp_path)
    changed = copy.deepcopy(storyboard)
    changed["music"]["prompt"] += " changed"
    results = plan(changed, outputs)
    assert_hits_except(results, {
        "music": {"music:score"},
        "assembly": {"vertical", "horizontal"},
    })


def test_subtitle_change_invalidates_assembly_only(storyboard, tmp_path):
    outputs = prime_cache(storyboard, tmp_path)
    changed = copy.deepcopy(storyboard)
    changed["shots"][1]["english_subtitle"] += " changed"
    results = plan(changed, outputs)
    assert_hits_except(results, {"assembly": {"vertical", "horizontal"}})


def test_export_change_invalidates_assembly_only(storyboard, tmp_path):
    outputs = prime_cache(storyboard, tmp_path)
    changed = copy.deepcopy(storyboard)
    changed["export"]["fps"] = 30
    results = plan(changed, outputs)
    assert_hits_except(results, {"assembly": {"vertical", "horizontal"}})


def test_force_overrides_valid_keyframe_cache(storyboard, tmp_path):
    outputs = prime_cache(storyboard, tmp_path)
    cache = CacheManager(outputs / "cache" / "manifest.json")
    result = keyframes.run(
        storyboard, outputs, cache, MockProvider(), False, force=True, shot_id="S2"
    )
    assert result == [("S2", "miss")]


def test_provider_model_and_generation_parameters_affect_keyframe_cache(storyboard):
    class ConfiguredMock(MockProvider):
        model_id = "mock-v2"

        @property
        def generation_parameters(self):
            return {"quality": "high"}

    shot = storyboard["shots"][0]
    original_key = keyframes.cache_key(storyboard, shot, MockProvider())
    changed_key = keyframes.cache_key(storyboard, shot, ConfiguredMock())
    assert original_key != changed_key


def test_provider_model_and_parameters_affect_every_generated_asset(storyboard):
    class ConfiguredMock(MockProvider):
        model_id = "mock-v2"

        @property
        def generation_parameters(self):
            return {"quality": "high"}

    shot = storyboard["shots"][0]
    original = MockProvider()
    changed = ConfiguredMock()
    image_key = keyframes.cache_key(storyboard, shot, original)
    assert motion.cache_key(shot, original, image_key) != motion.cache_key(
        shot, changed, image_key
    )
    assert music.cache_key(storyboard, original) != music.cache_key(storyboard, changed)
    assert narration.cache_key(storyboard, shot, original) != narration.cache_key(
        storyboard, shot, changed
    )


def test_reference_image_content_affects_keyframe_cache(storyboard, tmp_path):
    reference = tmp_path / "guide.png"
    reference.write_bytes(b"reference-v1")
    storyboard["characters"][0]["reference_images"] = [str(reference)]
    first = keyframes.cache_key(storyboard, storyboard["shots"][0], MockProvider())
    reference.write_bytes(b"reference-v2")
    second = keyframes.cache_key(storyboard, storyboard["shots"][0], MockProvider())
    assert first != second
