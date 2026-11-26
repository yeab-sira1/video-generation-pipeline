import json
import subprocess
import sys

from pipeline.validate import validate_storyboard


def make_valid_storyboard():
    return {
        "schema_version": 1,
        "project": {
            "title": "Test",
            "description": "Test storyboard",
            "target_audience": "Test audience",
            "narration_language": "am",
            "target_duration_s": 84,
            "visual_style": "Test style",
            "color_palette": ["earth"],
            "cinematic_direction": "No generated text",
        },
        "characters": [
            {
                "id": "PERSON",
                "display_name": "Person",
                "visual_description": "A fictional person",
                "is_real_person": False,
                "consent_record": None,
            }
        ],
        "music": {
            "prompt": "Instrumental test music",
            "mood": "Somber",
            "instrumental": True,
            "timing_status": "provisional_until_radio_cut",
            "cues": [
                {
                    "id": "M01",
                    "start_s": 0,
                    "end_s": 10,
                    "start_shot": "S01",
                    "end_shot": "S01",
                    "instruction": "Low drone",
                }
            ],
        },
        "shots": [
            {
                "id": f"S{i:02d}",
                "duration_s": 8,
                "motion_method": "ken_burns" if i == 1 else "wan_i2v",
                "narrative_purpose": f"Reason {i}",
                "location": "Test location",
                "characters": ["PERSON"] if i == 1 else [],
                "image_prompt": "A quiet landscape with natural light",
                "motion_prompt": "Slow push-in",
                "camera_movement": "slow push-in",
                "narration": "Amharic narration",
                "english_subtitle": "English subtitle",
                "sound_design": "M01 low room tone" if i == 1 else "Room tone",
                "seed": None,
                "subtitle_chunks": [],
            }
            for i in range(1, 9)
        ],
        "export": {
            "formats": {
                "vertical": {"width": 1080, "height": 1920},
                "horizontal": {"width": 1920, "height": 1080},
            },
            "fps": 24,
            "video_codec": "h264",
            "audio_codec": "aac",
            "subtitles": {"enabled": True, "language": "en"},
            "end_card": {"duration_s": 4, "ai_disclosure": "AI-generated content"},
        },
    }


def test_valid_fixture():
    assert validate_storyboard(make_valid_storyboard()) == []


def test_invalid_shot_count():
    data = make_valid_storyboard()
    data["shots"] = data["shots"][:7]
    assert any("8 and 12" in error for error in validate_storyboard(data))


def test_invalid_duplicate_shot_ids():
    data = make_valid_storyboard()
    data["shots"][1]["id"] = data["shots"][0]["id"]
    assert any("duplicate shot id" in error for error in validate_storyboard(data))


def test_invalid_consecutive_shot_ids():
    data = make_valid_storyboard()
    data["shots"][3]["id"] = "S99"
    assert any("consecutive" in error for error in validate_storyboard(data))


def test_invalid_character_reference():
    data = make_valid_storyboard()
    data["shots"][0]["characters"] = ["UNKNOWN"]
    assert any("UNKNOWN" in error for error in validate_storyboard(data))


def test_invalid_music_cue_reference():
    data = make_valid_storyboard()
    data["shots"][0]["sound_design"] = "M99 cue"
    assert any("M99" in error for error in validate_storyboard(data))


def test_invalid_music_cue_shot_reference():
    data = make_valid_storyboard()
    data["music"]["cues"][0]["start_shot"] = "S99"
    assert any("start_shot" in error for error in validate_storyboard(data))


def test_seed_strategy_uses_one_based_order():
    data = make_valid_storyboard()
    data["project"]["base_seed"] = 2026
    for index, shot in enumerate(data["shots"], start=1):
        shot["seed"] = 2026 + index
    assert validate_storyboard(data) == []


def test_invalid_seed_strategy():
    data = make_valid_storyboard()
    data["project"]["base_seed"] = 2026
    for index, shot in enumerate(data["shots"], start=1):
        shot["seed"] = 2026 + index
    data["shots"][2]["seed"] = 9999
    assert any("expected 2029" in error for error in validate_storyboard(data))


def test_invalid_motion_method():
    data = make_valid_storyboard()
    data["shots"][0]["motion_method"] = "other"
    assert any("motion_method" in error for error in validate_storyboard(data))


def test_invalid_empty_reason():
    data = make_valid_storyboard()
    data["shots"][0]["narrative_purpose"] = "  "
    assert any("narrative_purpose" in error for error in validate_storyboard(data))


def test_invalid_total_duration():
    data = make_valid_storyboard()
    for shot in data["shots"]:
        shot["duration_s"] = 1
    assert any("60-90 seconds" in error for error in validate_storyboard(data))


def test_invalid_image_prompt_with_rendered_words():
    data = make_valid_storyboard()
    data["shots"][0]["image_prompt"] = "A road sign with the words Hello"
    assert any("render text" in error for error in validate_storyboard(data))


def test_cli_exit_code(tmp_path):
    path = tmp_path / "storyboard.json"
    path.write_text(json.dumps(make_valid_storyboard()), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "pipeline.validate", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "Valid storyboard:" in result.stdout
