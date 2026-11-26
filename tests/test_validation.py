import copy
import json
from pathlib import Path

import pytest

from heritage_pipeline.validation import (
    StoryboardValidationError,
    load_and_validate,
    semantic_validate,
)


def test_valid_storyboard_loading(storyboard, tmp_path):
    path = tmp_path / "storyboard.json"
    path.write_text(json.dumps(storyboard), encoding="utf-8")
    assert load_and_validate(path).shots[0]["id"] == "S1"


def test_example_storyboard_valid():
    root = Path(__file__).resolve().parents[1]
    assert load_and_validate(root / "storyboard.example.json").data["schema_version"] == 1


def test_invalid_schema_rejection(storyboard, tmp_path):
    invalid = copy.deepcopy(storyboard)
    invalid["project"].pop("title")
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(invalid), encoding="utf-8")
    with pytest.raises(StoryboardValidationError):
        load_and_validate(path)


def test_semantic_duration(storyboard):
    invalid = copy.deepcopy(storyboard)
    invalid["shots"][0]["duration_s"] = 1
    invalid["shots"][1]["duration_s"] = 1
    with pytest.raises(StoryboardValidationError):
        semantic_validate(invalid)


def test_unique_shot_ids(storyboard):
    invalid = copy.deepcopy(storyboard)
    invalid["shots"][1]["id"] = invalid["shots"][0]["id"]
    with pytest.raises(StoryboardValidationError):
        semantic_validate(invalid)


def test_real_person_requires_consent(storyboard):
    invalid = copy.deepcopy(storyboard)
    invalid["characters"][0]["is_real_person"] = True
    invalid["characters"][0]["consent_record"] = None
    with pytest.raises(StoryboardValidationError):
        semantic_validate(invalid)
