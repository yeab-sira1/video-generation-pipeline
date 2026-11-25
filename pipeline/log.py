import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping


ROOT = Path(__file__).resolve().parents[1]
RUNS_LOG = ROOT / "runs.jsonl"
SECRET_FIELD = re.compile(r"(api[_-]?key|token|authorization|secret)", re.IGNORECASE)
SECRET_ASSIGNMENT = re.compile(
    r"(?i)(api[_-]?key|token|authorization|secret)\s*[:=]\s*['\"]?[^\s,'\"]+"
)
BEARER_VALUE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*")


def redact(value: Any, secrets: Iterable[str] = ()) -> Any:
    secret_values = tuple(secret for secret in secrets if secret)
    if isinstance(value, Mapping):
        return {
            key: "[REDACTED]"
            if SECRET_FIELD.search(str(key))
            else redact(item, secret_values)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item, secret_values) for item in value]
    if isinstance(value, str):
        result = SECRET_ASSIGNMENT.sub("[REDACTED]", value)
        result = BEARER_VALUE.sub("Bearer [REDACTED]", result)
        for secret in secret_values:
            result = result.replace(secret, "[REDACTED]")
        return result
    return value


def append_call(
    *,
    stage: str,
    provider: str,
    model: str,
    params: Mapping[str, Any],
    seed: int | None,
    latency_seconds: float,
    status: str,
    error: str | None,
    cost_note: str,
    output_path: str | None,
    secrets: Iterable[str] = (),
    log_path: Path = RUNS_LOG,
) -> None:
    if status not in {"ok", "error"}:
        raise ValueError("status must be 'ok' or 'error'")
    if status == "ok" and error is not None:
        raise ValueError("successful calls must have error=None")
    if status == "error" and error is None:
        raise ValueError("failed calls must include an error message")

    record = {
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "stage": stage,
        "provider": provider,
        "model": model,
        "params": dict(params),
        "seed": seed,
        "latency_seconds": latency_seconds,
        "status": status,
        "error": error,
        "cost_note": cost_note,
        "output_path": output_path,
    }
    safe_record = redact(record, secrets)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(safe_record, sort_keys=True, allow_nan=False) + "\n")
