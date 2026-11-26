import copy

import pytest

from heritage_pipeline.validation import StoryboardValidationError, semantic_validate


def test_unknown_character_reference(storyboard):
    invalid = copy.deepcopy(storyboard)
    invalid["shots"][0]["characters"] = ["missing"]
    with pytest.raises(StoryboardValidationError):
        semantic_validate(invalid)


def test_required_narration_and_subtitle(storyboard):
    invalid = copy.deepcopy(storyboard)
    invalid["shots"][0]["narration"] = ""
    invalid["shots"][0]["english_subtitle"] = ""
    with pytest.raises(StoryboardValidationError):
        semantic_validate(invalid)
