import logging
import hashlib
from pathlib import Path
from typing import Any

from ..core.cache import CacheManager
from ..core.hashing import stable_hash
from ..providers.base import Provider
from ..providers.execution import execute_provider
from ..core.run_logger import RunLogger

log = logging.getLogger("heritage-pipeline")


def keyframe_inputs(storyboard: dict[str, Any], shot: dict[str, Any]) -> dict[str, Any]:
    characters = []
    for character in storyboard["characters"]:
        if character["id"] not in shot.get("characters", []):
            continue
        item = {
            "id": character["id"],
            "display_name": character["display_name"],
            "visual_description": character["visual_description"],
            "continuity": character.get("continuity", ""),
        }
        references = []
        for reference in character.get("reference_images", []):
            path = Path(reference)
            if not path.is_file():
                raise FileNotFoundError(
                    f"Character reference image for {shot['id']} does not exist: {path}"
                )
            references.append({
                "path": str(path),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            })
        item["reference_image_fingerprints"] = references
        characters.append(item)
    return {
        "project_style": storyboard["project"]["visual_style"],
        "palette": storyboard["project"]["color_palette"],
        "cinematic_direction": storyboard["project"]["cinematic_direction"],
        "image_prompt": shot["image_prompt"],
        "seed": shot.get("seed"),
        "continuity": characters,
    }


def cache_key(storyboard: dict[str, Any], shot: dict[str, Any], provider: Provider) -> str:
    return stable_hash(provider.cache_identity(keyframe_inputs(storyboard, shot)))


def run(
    storyboard: dict[str, Any],
    outputs_dir: Path,
    cache: CacheManager,
    provider: Provider,
    dry_run: bool,
    force: bool = False,
    shot_id: str | None = None,
    run_logger: RunLogger | None = None,
) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []
    target_dir = outputs_dir / "keyframes"
    target_dir.mkdir(parents=True, exist_ok=True)

    for shot in storyboard["shots"]:
        if shot_id and shot["id"] != shot_id:
            continue
        request = keyframe_inputs(storyboard, shot)
        key = stable_hash(provider.cache_identity(request))
        target = target_dir / f"{shot['id']}.png"
        hit = cache.hit(f"keyframe:{shot['id']}", key, target)
        if hit and not force:
            log.info("Keyframe cache hit: %s", shot["id"])
            results.append((shot["id"], "hit"))
            continue
        if dry_run:
            log.info("Keyframe cache miss (dry-run, no provider call): %s", shot["id"])
            results.append((shot["id"], "miss"))
            continue
        logger = run_logger or RunLogger(outputs_dir / "runs.jsonl")
        execute_provider(provider, request, target, "keyframes", shot["id"], logger)
        cache.record(f"keyframe:{shot['id']}", key, target)
        log.info("Generated keyframe: %s", shot["id"])
        results.append((shot["id"], "miss"))
    return results
