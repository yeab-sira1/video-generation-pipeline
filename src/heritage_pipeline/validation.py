import json
from pathlib import Path
from typing import Any

import jsonschema

from .models import Storyboard


class StoryboardValidationError(ValueError):
    pass


def load_and_validate(storyboard_path: Path) -> Storyboard:
    with storyboard_path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)

    schema_path = Path(__file__).resolve().parents[2] / "schemas" / "storyboard.schema.json"
    if not schema_path.exists():
        raise StoryboardValidationError(f"Storyboard schema not found: {schema_path}")
    with schema_path.open("r", encoding="utf-8") as handle:
        schema = json.load(handle)
    try:
        jsonschema.validate(data, schema)
    except jsonschema.ValidationError as exc:
        raise StoryboardValidationError(f"Schema validation failed: {exc.message}") from exc

    semantic_validate(data)
    return Storyboard(data)


def semantic_validate(data: dict[str, Any]) -> None:
    shots = data["shots"]
    ids = [shot["id"] for shot in shots]
    if len(ids) != len(set(ids)):
        raise StoryboardValidationError("Shot IDs must be unique.")

    total = sum(float(shot["duration_s"]) for shot in shots)
    if not 60 <= total <= 90:
        raise StoryboardValidationError(
            f"Total shot duration must be 60-90 seconds; found {total:g}."
        )

    character_ids = {character["id"] for character in data["characters"]}
    for shot in shots:
        missing_fields = [
            name for name in ("narration", "english_subtitle") if not shot.get(name)
        ]
        if missing_fields:
            raise StoryboardValidationError(
                f"Shot {shot['id']} is missing required text: {missing_fields}"
            )
        unknown = set(shot.get("characters", [])) - character_ids
        if unknown:
            raise StoryboardValidationError(
                f"Shot {shot['id']} references unknown characters: {sorted(unknown)}"
            )

    for character in data["characters"]:
        if character["is_real_person"] and not character.get("consent_record"):
            raise StoryboardValidationError(
                f"Real-person character '{character['id']}' requires a consent_record."
            )

    export = data["export"]
    formats = export["formats"]
    if (formats["vertical"]["width"], formats["vertical"]["height"]) != (1080, 1920):
        raise StoryboardValidationError("Vertical export must be 1080x1920.")
    if (formats["horizontal"]["width"], formats["horizontal"]["height"]) != (1920, 1080):
        raise StoryboardValidationError("Horizontal export must be 1920x1080.")
