from dataclasses import dataclass, field
from typing import Any


@dataclass
class Storyboard:
    data: dict[str, Any]

    @property
    def project(self) -> dict[str, Any]:
        return self.data["project"]

    @property
    def characters(self) -> list[dict[str, Any]]:
        return self.data["characters"]

    @property
    def music(self) -> dict[str, Any]:
        return self.data["music"]

    @property
    def shots(self) -> list[dict[str, Any]]:
        return self.data["shots"]

    @property
    def export(self) -> dict[str, Any]:
        return self.data["export"]
