import json
from pathlib import Path
from typing import Any


class CacheManager:
    def __init__(self, manifest_path: Path):
        self.manifest_path = manifest_path
        self.entries = self._load()

    def _load(self) -> dict[str, Any]:
        if not self.manifest_path.exists():
            return {}
        return json.loads(self.manifest_path.read_text(encoding="utf-8"))

    def save(self) -> None:
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        self.manifest_path.write_text(
            json.dumps(self.entries, indent=2, sort_keys=True),
            encoding="utf-8",
        )

    def hit(self, asset_id: str, cache_key: str, asset_path: Path) -> bool:
        return self._hit(asset_id, cache_key, asset_path, set())

    def _hit(
        self,
        asset_id: str,
        cache_key: str | None,
        asset_path: Path | None,
        visiting: set[str],
    ) -> bool:
        if asset_id in visiting:
            return False
        entry = self.entries.get(asset_id)
        if not entry or not cache_key or entry.get("key") != cache_key:
            return False
        stored_path = asset_path or Path(entry.get("path", ""))
        if not stored_path.is_file():
            return False
        visiting.add(asset_id)
        for dependency in entry.get("dependencies", []):
            dependency_entry = self.entries.get(dependency)
            if not dependency_entry or not self._hit(
                dependency,
                dependency_entry.get("key"),
                None,
                visiting,
            ):
                return False
        visiting.remove(asset_id)
        return True

    def record(
        self,
        asset_id: str,
        cache_key: str,
        asset_path: Path,
        dependencies: list[str] | None = None,
    ) -> None:
        self.entries[asset_id] = {
            "key": cache_key,
            "path": str(asset_path),
            "dependencies": dependencies or [],
        }
        self.save()
