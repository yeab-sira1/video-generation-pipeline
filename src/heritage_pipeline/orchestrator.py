import logging
from pathlib import Path

from .core.cache import CacheManager
from .core.run_logger import RunLogger
from .providers.factory import get_provider
from .stages import assembly, keyframes, motion, music, narration

log = logging.getLogger("heritage-pipeline")


def expected_asset_keys(storyboard, providers) -> dict[str, str]:
    data = storyboard.data
    expected = {}
    for shot in data["shots"]:
        image_key = keyframes.cache_key(data, shot, providers["keyframes"])
        expected[f"keyframe:{shot['id']}"] = image_key
        expected[f"motion:{shot['id']}"] = motion.cache_key(
            shot, providers["motion"], image_key
        )
        expected[f"narration:{shot['id']}"] = narration.cache_key(
            data, shot, providers["narration"]
        )
    expected["music:score"] = music.cache_key(data, providers["music"])
    return expected


def run_pipeline(
    storyboard,
    outputs_dir: Path,
    runs_log: Path,
    dry_run: bool,
    stage: str,
    force: bool = False,
    shot_id: str | None = None,
    provider_names: dict[str, str] | None = None,
) -> dict[str, list[tuple[str, str]]]:
    provider_names = provider_names or {}
    cache = CacheManager(outputs_dir / "cache" / "manifest.json")
    results: dict[str, list[tuple[str, str]]] = {}
    data = storyboard.data
    stages = ("keyframes", "motion", "music", "narration", "assembly")
    if stage not in (*stages, "all"):
        raise ValueError(f"Unknown stage {stage!r}.")
    if shot_id and shot_id not in {shot["id"] for shot in data["shots"]}:
        raise ValueError(f"Unknown shot ID {shot_id!r}.")
    selected = set(stages) if stage == "all" else {stage}
    # Assembly fingerprints all upstream assets, so it needs provider identities
    # even when the generation stages are not selected.
    provider_stages = set(stages[:-1]) if "assembly" in selected else selected.intersection(stages[:-1])
    if "motion" in selected:
        provider_stages.add("keyframes")
    env_names = {
        "keyframes": "image",
        "motion": "video",
        "music": "music",
        "narration": "narration",
    }
    providers = {
        kind: get_provider(provider_names.get(env_names[kind], "mock"))
        for kind in provider_stages
    }
    run_logger = RunLogger(runs_log)

    if "keyframes" in selected:
        results["keyframes"] = keyframes.run(
            data, outputs_dir, cache, providers["keyframes"], dry_run, force, shot_id, run_logger
        )
    if "motion" in selected:
        results["motion"] = motion.run(
            data, outputs_dir, cache, providers["motion"], dry_run, force, shot_id,
            run_logger, providers["keyframes"],
        )
    if "music" in selected:
        results["music"] = music.run(
            data, outputs_dir, cache, providers["music"], dry_run, force, run_logger
        )
    if "narration" in selected:
        results["narration"] = narration.run(
            data, outputs_dir, cache, providers["narration"], dry_run, force, shot_id,
            run_logger,
        )
    if "assembly" in selected:
        expected = expected_asset_keys(storyboard, providers)
        results["assembly"] = assembly.run(
            data, outputs_dir, cache, dry_run, force, expected
        )

    log.info("Finished stage selection: %s", ", ".join(sorted(selected)))
    return results
