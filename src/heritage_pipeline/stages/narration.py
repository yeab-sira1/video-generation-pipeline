import logging
from pathlib import Path
from typing import Any

from ..core.cache import CacheManager
from ..core.hashing import stable_hash
from ..providers.base import Provider
from ..providers.execution import execute_provider
from ..core.run_logger import RunLogger

log = logging.getLogger("heritage-pipeline")


def request_inputs(storyboard: dict[str, Any], shot: dict[str, Any]) -> dict[str, Any]:
    return {
        "text": shot["narration"],
        "language": storyboard["project"]["narration_language"],
        "voice_settings": {},
    }


def cache_key(storyboard: dict[str, Any], shot: dict[str, Any], provider: Provider) -> str:
    return stable_hash(provider.cache_identity(request_inputs(storyboard, shot)))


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
    target_dir = outputs_dir / "narration"
    target_dir.mkdir(parents=True, exist_ok=True)
    for shot in storyboard["shots"]:
        if shot_id and shot["id"] != shot_id:
            continue
        request = request_inputs(storyboard, shot)
        inputs = provider.cache_identity(request)
        key = stable_hash(inputs)
        target = target_dir / f"{shot['id']}.wav"
        hit = cache.hit(f"narration:{shot['id']}", key, target)
        if hit and not force:
            log.info("Narration cache hit: %s", shot["id"])
            results.append((shot["id"], "hit"))
        elif dry_run:
            log.info("Narration cache miss (dry-run, no provider call): %s", shot["id"])
            results.append((shot["id"], "miss"))
        else:
            logger = run_logger or RunLogger(outputs_dir / "runs.jsonl")
            execute_provider(provider, request, target, "narration", shot["id"], logger)
            cache.record(f"narration:{shot['id']}", key, target)
            log.info("Generated narration: %s", shot["id"])
            results.append((shot["id"], "miss"))
    return results
