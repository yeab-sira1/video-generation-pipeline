import logging
from pathlib import Path
from typing import Any

from ..core.cache import CacheManager
from ..core.hashing import stable_hash
from ..providers.base import Provider
from ..providers.execution import execute_provider
from ..core.run_logger import RunLogger

log = logging.getLogger("heritage-pipeline")


def request_inputs(storyboard: dict[str, Any]) -> dict[str, Any]:
    music = storyboard["music"]
    return {
        "prompt": music["prompt"],
        "mood": music["mood"],
        "instrumental": music["instrumental"],
        "cues": music.get("cues", []),
        "duration_s": (
            sum(float(s["duration_s"]) for s in storyboard["shots"])
            + float(storyboard["export"]["end_card"]["duration_s"])
        ),
    }


def cache_key(storyboard: dict[str, Any], provider: Provider) -> str:
    return stable_hash(provider.cache_identity(request_inputs(storyboard)))


def run(
    storyboard: dict[str, Any],
    outputs_dir: Path,
    cache: CacheManager,
    provider: Provider,
    dry_run: bool,
    force: bool = False,
    run_logger: RunLogger | None = None,
) -> list[tuple[str, str]]:
    request = request_inputs(storyboard)
    inputs = provider.cache_identity(request)
    key = stable_hash(inputs)
    target = outputs_dir / "music" / "score.wav"
    target.parent.mkdir(parents=True, exist_ok=True)
    hit = cache.hit("music:score", key, target)
    if hit and not force:
        log.info("Music cache hit")
        return [("music:score", "hit")]
    if dry_run:
        log.info("Music cache miss (dry-run, no provider call)")
        return [("music:score", "miss")]
    logger = run_logger or RunLogger(outputs_dir / "runs.jsonl")
    execute_provider(provider, request, target, "music", "music:score", logger)
    cache.record("music:score", key, target)
    log.info("Generated music")
    return [("music:score", "miss")]
