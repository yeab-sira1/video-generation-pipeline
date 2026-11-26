import json
from pathlib import Path

import pytest


@pytest.fixture
def storyboard(tmp_path: Path) -> dict:
    characters = [
        {
            "id": "guide",
            "display_name": "Guide",
            "visual_description": "Fictional silhouette",
            "reference_images": [],
            "continuity": "",
            "is_real_person": False,
            "consent_record": None,
        }
    ]
    shots = []
    for index in range(6):
        shots.append({
            "id": f"S{index + 1}",
            "duration_s": 12,
            "narrative_purpose": "Test purpose",
            "location": "Test location",
            "characters": ["guide"],
            "image_prompt": f"Test image {index}",
            "motion_prompt": f"Test motion {index}",
            "camera_movement": "Slow pan",
            "narration": f"Test narration {index}",
            "english_subtitle": f"Test subtitle {index}",
            "sound_design": "",
            "seed": index,
        })
    return {
        "schema_version": 1,
        "project": {
            "title": "Test",
            "description": "Test film",
            "target_audience": "Test audience",
            "narration_language": "en",
            "target_duration_s": 72,
            "visual_style": "Test style",
            "color_palette": ["#000000"],
            "cinematic_direction": "Test direction",
        },
        "characters": characters,
        "music": {
            "prompt": "Test instrumental",
            "mood": "reflective",
            "instrumental": True,
            "cues": [],
        },
        "shots": shots,
        "export": {
            "formats": {
                "vertical": {"width": 1080, "height": 1920},
                "horizontal": {"width": 1920, "height": 1080},
            },
            "fps": 24,
            "video_codec": "h264",
            "audio_codec": "aac",
            "subtitles": {"enabled": True, "language": "en"},
            "end_card": {"duration_s": 4, "ai_disclosure": "AI-assisted production"},
        },
    }
