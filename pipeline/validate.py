import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import jsonschema


SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schemas" / "storyboard.schema.json"


def validate_storyboard(data: Any, schema_path: Path = SCHEMA_PATH) -> list[str]:
    errors: list[str] = []

    try:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [f"$: schema file not found: {schema_path}"]
    except json.JSONDecodeError as exc:
        return [f"$: invalid schema JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"]

    try:
        jsonschema.validate(instance=data, schema=schema)
    except jsonschema.ValidationError as exc:
        location = "$" + "".join(
            f"[{part}]" if isinstance(part, int) else f".{part}"
            for part in exc.absolute_path
        )
        errors.append(f"{location}: {exc.message}")
    except jsonschema.SchemaError as exc:
        errors.append(f"$: invalid JSON schema: {exc.message}")
        return errors

    if not isinstance(data, dict):
        return errors

    shots = data.get("shots")
    if not isinstance(shots, list):
        return errors

    if not 8 <= len(shots) <= 12:
        errors.append(
            f"$.shots: expected between 8 and 12 shots, found {len(shots)}"
        )

    ids: list[str] = []
    for index, shot in enumerate(shots):
        base = f"$.shots[{index}]"
        if not isinstance(shot, dict):
            continue

        shot_id = shot.get("id")
        if isinstance(shot_id, str):
            ids.append(shot_id)

        reason = shot.get("narrative_purpose")
        if not isinstance(reason, str) or not reason.strip():
            errors.append(f"{base}.narrative_purpose: reason must be a non-empty string")

        image_prompt = shot.get("image_prompt")
        if isinstance(image_prompt, str):
            prompt = image_prompt.lower()
            rendered_text = re.search(
                r"\b(add|include|insert|render|display|write|show|bake|embed|spell)\b"
                r"[^.!?]*(\btext\b|\bwords?\b|\btitles?\b|\bcaptions?\b|\bletters?\b|\bsubtitles?\b)",
                prompt,
            )
            if not rendered_text:
                rendered_text = re.search(
                    r"\b(with|showing|contains?|spelling|printed)\b"
                    r"[^.!?]*(\btext\b|\bwords?\b|\btitles?\b|\bcaptions?\b|\bletters?\b|\blettering\b)",
                    prompt,
                )
            if rendered_text:
                errors.append(
                    f"{base}.image_prompt: image prompt asks to render text inside the image"
                )

    if len(ids) != len(set(ids)):
        seen: set[str] = set()
        for index, shot in enumerate(shots):
            shot_id = shot.get("id") if isinstance(shot, dict) else None
            if isinstance(shot_id, str):
                if shot_id in seen:
                    errors.append(
                        f"$.shots[{index}].id: duplicate shot id '{shot_id}'"
                    )
                seen.add(shot_id)

    suffixes: list[int] = []
    for index, shot in enumerate(shots):
        if not isinstance(shot, dict):
            continue
        match = re.search(r"(\d+)$", str(shot.get("id", "")))
        if match:
            suffixes.append(int(match.group(1)))
        else:
            errors.append(
                f"$.shots[{index}].id: shot id must end in a consecutive numeric suffix"
            )

    if len(suffixes) == len(shots):
        first = suffixes[0]
        if suffixes != list(range(first, first + len(shots))):
            errors.append(
                f"$.shots: shot id numeric suffixes must be consecutive in order"
            )

    base_seed = data.get("project", {}).get("base_seed") if isinstance(data.get("project"), dict) else None
    if isinstance(base_seed, int) and not isinstance(base_seed, bool):
        for index, shot in enumerate(shots):
            if not isinstance(shot, dict):
                continue
            expected_seed = base_seed + index + 1
            if shot.get("seed") != expected_seed:
                errors.append(
                    f"$.shots[{index}].seed: expected {expected_seed} from base_seed and 1-based shot order"
                )

    character_ids = {
        character.get("id")
        for character in data.get("characters", [])
        if isinstance(character, dict)
    }
    for index, shot in enumerate(shots):
        if not isinstance(shot, dict):
            continue
        for character_id in shot.get("characters", []):
            if character_id not in character_ids:
                errors.append(
                    f"$.shots[{index}].characters: referenced character '{character_id}' does not exist"
                )

    music = data.get("music")
    cue_ids: set[str] = set()
    if isinstance(music, dict):
        cues = music.get("cues", [])
        if isinstance(cues, list):
            cue_ids = {
                cue.get("id")
                for cue in cues
                if isinstance(cue, dict) and isinstance(cue.get("id"), str)
            }
            shot_ids = {
                shot.get("id")
                for shot in shots
                if isinstance(shot, dict) and isinstance(shot.get("id"), str)
            }
            for cue_index, cue in enumerate(cues):
                if not isinstance(cue, dict):
                    continue
                for field in ("start_shot", "end_shot"):
                    shot_id = cue.get(field)
                    if shot_id is not None and shot_id not in shot_ids:
                        errors.append(
                            f"$.music.cues[{cue_index}].{field}: referenced shot '{shot_id}' does not exist"
                        )

    for index, shot in enumerate(shots):
        if not isinstance(shot, dict):
            continue
        serialized = json.dumps(shot, ensure_ascii=False)
        for cue_id in sorted(set(re.findall(r"\bM\d+\b", serialized))):
            if cue_id not in cue_ids:
                errors.append(
                    f"$.shots[{index}]: referenced music cue '{cue_id}' does not exist"
                )

    end_card = data.get("export", {}).get("end_card", {}) if isinstance(data.get("export"), dict) else {}
    duration = sum(
        float(shot["duration_s"])
        for shot in shots
        if isinstance(shot, dict) and isinstance(shot.get("duration_s"), (int, float))
    )
    if isinstance(end_card, dict) and isinstance(end_card.get("duration_s"), (int, float)):
        duration += float(end_card["duration_s"])
    if not 60 <= duration <= 90:
        errors.append(
            f"$.export.end_card: total duration including end card must be 60-90 seconds, found {duration:g}"
        )

    return errors


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError("top-level JSON value must be an object")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a heritage storyboard")
    parser.add_argument("path", help="Path to storyboard JSON")
    args = parser.parse_args(argv)

    path = Path(args.path)
    try:
        data = load_json(path)
    except FileNotFoundError:
        print(f"$: file not found: {path}", file=sys.stderr)
        return 1
    except json.JSONDecodeError as exc:
        print(
            f"$: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}",
            file=sys.stderr,
        )
        return 1
    except ValueError as exc:
        print(f"$: {exc}", file=sys.stderr)
        return 1

    errors = validate_storyboard(data)
    if errors:
        print("Validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print(f"Valid storyboard: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
