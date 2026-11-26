import logging
from pathlib import Path
from typing import Any

from ..core.cache import CacheManager
from ..core.hashing import stable_hash
from ..providers.base import Provider
from ..providers.execution import execute_provider
from ..core.run_logger import RunLogger
from .keyframes import cache_key as keyframe_cache_key

log = logging.getLogger("heritage-pipeline")


def request_inputs(shot: dict[str, Any], keyframe_key: str) -> dict[str, Any]:
    return {
        "motion_prompt": shot["motion_prompt"],
        "camera_movement": shot["camera_movement"],
        "duration_s": shot["duration_s"],
        "seed": shot.get("seed"),
        "keyframe_dependency": keyframe_key,
    }


def cache_key(shot: dict[str, Any], provider: Provider, keyframe_key: str) -> str:
    return stable_hash(provider.cache_identity(request_inputs(shot, keyframe_key)))


def run(
    storyboard: dict[str, Any],
    outputs_dir: Path,
    cache: CacheManager,
    provider: Provider,
    dry_run: bool,
    force: bool = False,
    shot_id: str | None = None,
    run_logger: RunLogger | None = None,
    keyframe_provider: Provider | None = None,
) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []
    target_dir = outputs_dir / "shots"
    target_dir.mkdir(parents=True, exist_ok=True)

    for shot in storyboard["shots"]:
        if shot_id and shot["id"] != shot_id:
            continue
        keyframe_entry = cache.entries.get(f"keyframe:{shot['id']}")
        keyframe_path = outputs_dir / "keyframes" / f"{shot['id']}.png"
        image_provider = keyframe_provider or provider
        expected_keyframe_key = keyframe_cache_key(storyboard, shot, image_provider)
        if not dry_run and (
            not keyframe_entry
            or keyframe_entry.get("key") != expected_keyframe_key
            or not keyframe_path.is_file()
        ):
            raise RuntimeError(
                f"Motion stage requires a current generated keyframe for {shot['id']}: "
                f"{keyframe_path}. Run the keyframes stage after changing its inputs."
            )
        keyframe_key = expected_keyframe_key
        request = request_inputs(shot, keyframe_key)
        inputs = provider.cache_identity(request)
        key = stable_hash(inputs)
        target = target_dir / f"{shot['id']}.mp4"
        hit = cache.hit(f"motion:{shot['id']}", key, target)
        if hit and not force:
            log.info("Moving-shot cache hit: %s", shot["id"])
            results.append((shot["id"], "hit"))
        elif dry_run:
            log.info("Moving-shot cache miss (dry-run, no provider call): %s", shot["id"])
            results.append((shot["id"], "miss"))
        else:
            logger = run_logger or RunLogger(outputs_dir / "runs.jsonl")
            execute_provider(provider, request, target, "motion", shot["id"], logger)
            cache.record(
                f"motion:{shot['id']}", key, target,
                [f"keyframe:{shot['id']}"],
            )
            log.info("Generated moving shot: %s", shot["id"])
            results.append((shot["id"], "miss"))
    return results
