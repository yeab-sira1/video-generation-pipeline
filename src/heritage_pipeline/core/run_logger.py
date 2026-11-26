import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SECRET_PATTERNS = (
    re.compile(r"(api[_-]?key|token|authorization|secret)", re.I),
)
SECRET_VALUE_PATTERNS = (
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]+=*", re.I),
    re.compile(r"\b(?:sk|key|token|secret)[-_][A-Za-z0-9_-]{12,}\b", re.I),
    re.compile(
        r"(?i)(api[_-]?key|token|authorization|secret)\s*[:=]\s*['\"]?[^\s,'\"]+"
    ),
)


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: "[REDACTED]" if any(p.search(str(key)) for p in SECRET_PATTERNS) else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, str):
        for pattern in SECRET_VALUE_PATTERNS:
            value = pattern.sub("[REDACTED]", value)
    return value


class RunLogger:
    def __init__(self, path: Path):
        self.path = path

    def record(self, record: dict[str, Any]) -> None:
        payload = redact(record)
        payload["timestamp"] = datetime.now(timezone.utc).isoformat()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, sort_keys=True, allow_nan=False) + "\n")
