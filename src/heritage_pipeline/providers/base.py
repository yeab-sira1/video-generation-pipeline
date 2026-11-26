from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any


class ProviderNotConfigured(RuntimeError):
    pass


class Provider(ABC):
    name: str
    model_id = "unspecified"
    is_external = True

    @property
    def generation_parameters(self) -> dict[str, Any]:
        return {}

    def cache_identity(self, request: dict[str, Any]) -> dict[str, Any]:
        return {
            "provider": self.name,
            "model": self.model_id,
            "generation_parameters": self.generation_parameters,
            "request": request,
        }

    @abstractmethod
    def generate(self, parameters: dict[str, Any], target: Path) -> Path:
        """Generate an asset. Return the resulting path."""
        raise NotImplementedError
