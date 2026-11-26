from pathlib import Path
from typing import Any

from .base import Provider


class MockProvider(Provider):
    name = "mock"
    model_id = "local-marker-v1"
    is_external = False

    def generate(self, parameters: dict[str, Any], target: Path) -> Path:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            "Mock generated asset. No external model was called.\n"
            + str(parameters),
            encoding="utf-8",
        )
        return target
