from heritage_pipeline.core.cache import CacheManager
from heritage_pipeline.core.hashing import stable_hash


def test_cache_key_stability():
    inputs = {"prompt": "A", "seed": 12, "provider": "mock"}
    assert stable_hash(inputs) == stable_hash(dict(reversed(list(inputs.items()))))


def test_cache_key_changes_for_seed():
    assert stable_hash({"prompt": "A", "seed": 12}) != stable_hash({"prompt": "A", "seed": 13})


def test_cache_hit_and_miss(tmp_path):
    cache = CacheManager(tmp_path / "manifest.json")
    target = tmp_path / "asset.txt"
    target.write_text("asset", encoding="utf-8")
    key = stable_hash({"prompt": "A"})
    assert not cache.hit("keyframe:S1", key, target)
    cache.record("keyframe:S1", key, target)
    assert cache.hit("keyframe:S1", key, target)


def test_dependencies_recorded(tmp_path):
    cache = CacheManager(tmp_path / "manifest.json")
    target = tmp_path / "asset.txt"
    target.write_text("asset", encoding="utf-8")
    cache.record("motion:S1", "abc", target, ["keyframe:S1"])
    assert cache.entries["motion:S1"]["dependencies"] == ["keyframe:S1"]


def test_cache_hit_requires_existing_dependency_asset(tmp_path):
    cache = CacheManager(tmp_path / "manifest.json")
    upstream = tmp_path / "keyframe.png"
    downstream = tmp_path / "shot.mp4"
    upstream.write_bytes(b"upstream")
    downstream.write_bytes(b"downstream")
    cache.record("keyframe:S1", "image-key", upstream)
    cache.record("motion:S1", "motion-key", downstream, ["keyframe:S1"])
    assert cache.hit("motion:S1", "motion-key", downstream)
    upstream.unlink()
    assert not cache.hit("motion:S1", "motion-key", downstream)
