import logging
import time
from pathlib import Path
from typing import Any

from ..core.hashing import stable_hash
from ..core.run_logger import RunLogger
from .base import Provider

log = logging.getLogger("heritage-pipeline")


def execute_provider(
    provider: Provider,
    parameters: dict[str, Any],
    target: Path,
    stage: str,
    asset_id: str,
    run_logger: RunLogger,
    attempts: int = 3,
    retry_delay_s: float = 0.25,
) -> Path:
    """Call a provider; record every external attempt, never mock operations."""
    for attempt in range(1, attempts + 1):
        started = time.monotonic()
        try:
            generated = provider.generate(parameters, target)
            if not generated.exists():
                raise RuntimeError(
                    f"Provider {provider.name!r} returned a missing asset: {generated}"
                )
            if generated.resolve() != target.resolve():
                raise RuntimeError(
                    f"Provider {provider.name!r} wrote {generated}; expected {target}."
                )
            if provider.is_external:
                run_logger.record({
                    "stage": stage,
                    "asset_id": asset_id,
                    "provider": provider.name,
                    "model": provider.model_id,
                    "parameters": {
                        "provider": provider.generation_parameters,
                        "request": parameters,
                    },
                    "seed": parameters.get("seed"),
                    "prompt_fingerprint": stable_hash(parameters),
                    "latency_ms": round((time.monotonic() - started) * 1000, 3),
                    "status": "success",
                    "retry_attempt": attempt,
                    "cost": None,
                    "currency": None,
                    "error": None,
                })
            return generated
        except Exception as exc:
            if provider.is_external:
                run_logger.record({
                    "stage": stage,
                    "asset_id": asset_id,
                    "provider": provider.name,
                    "model": provider.model_id,
                    "parameters": {
                        "provider": provider.generation_parameters,
                        "request": parameters,
                    },
                    "seed": parameters.get("seed"),
                    "prompt_fingerprint": stable_hash(parameters),
                    "latency_ms": round((time.monotonic() - started) * 1000, 3),
                    "status": "failed",
                    "retry_attempt": attempt,
                    "cost": None,
                    "currency": None,
                    "error": f"{type(exc).__name__}: {exc}",
                })
            if attempt == attempts:
                raise
            time.sleep(retry_delay_s * (2 ** (attempt - 1)))
            log.warning(
                "Provider %s failed for %s on attempt %d/%d: %s",
                provider.name, asset_id, attempt, attempts, exc,
            )
    raise AssertionError("unreachable")
