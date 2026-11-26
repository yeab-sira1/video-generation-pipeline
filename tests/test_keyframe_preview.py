import json
import shutil

import pytest

from pipeline.keyframe_preview import _crop_filter, create_previews
from pipeline.keyframes import image_dimensions


def _write_ppm(path, width=32, height=32):
    path.parent.mkdir(parents=True, exist_ok=True)
    pixels = bytes((120, 80, 40)) * width * height
    path.write_bytes(
        f"P6\n{width} {height}\n255\n".encode("ascii") + pixels
    )


def test_preview_generation_makes_both_aspect_crops(tmp_path):
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        pytest.skip("ffmpeg is required for keyframe preview integration test")

    keyframe_dir = tmp_path / "keyframes"
    source = keyframe_dir / "shots" / "S05.ppm"
    _write_ppm(source)
    storyboard = {
        "export": {
            "formats": {
                "vertical": {"width": 90, "height": 160},
                "horizontal": {"width": 160, "height": 90},
            }
        }
    }

    previews = create_previews(
        storyboard,
        keyframe_dir=keyframe_dir,
        output_dir=tmp_path / "previews",
        ffmpeg=ffmpeg,
        log_path=tmp_path / "runs.jsonl",
    )

    assert len(previews) == 2
    dimensions = {
        path.name: image_dimensions(path.read_bytes())[1:]
        for path in previews
    }
    assert dimensions == {
        "S05_vertical.jpg": (90, 160),
        "S05_horizontal.jpg": (160, 90),
    }
    records = [
        json.loads(line)
        for line in (tmp_path / "runs.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len(records) == 2
    assert all(record["provider"] == "local_ffmpeg" for record in records)


def test_center_crop_filter_targets_exact_dimensions():
    assert _crop_filter(1080, 1920) == (
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920:(iw-ow)/2:(ih-oh)/2,setsar=1"
    )
