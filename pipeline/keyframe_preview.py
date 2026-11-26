import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

from .media import MediaCommandError, run_command


ROOT = Path(__file__).resolve().parents[1]
STORYBOARD_PATH = ROOT / "storyboard.json"
KEYFRAME_DIR = ROOT / "outputs" / "keyframes"
PREVIEW_DIR = KEYFRAME_DIR / "previews"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".ppm"}


class KeyframePreviewError(RuntimeError):
    pass


def _crop_filter(width: int, height: int) -> str:
    if width <= 0 or height <= 0:
        raise ValueError("Preview dimensions must be positive.")
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height}:(iw-ow)/2:(ih-oh)/2,setsar=1"
    )


def _source_images(keyframe_dir: Path) -> list[Path]:
    sources = []
    for subdirectory in ("characters", "shots"):
        root = keyframe_dir / subdirectory
        if root.is_dir():
            sources.extend(
                path
                for path in root.rglob("*")
                if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
            )
    return sorted(sources)


def create_previews(
    storyboard: dict[str, Any],
    *,
    keyframe_dir: Path = KEYFRAME_DIR,
    output_dir: Path = PREVIEW_DIR,
    ffmpeg: str | None = None,
    log_path: Path | None = None,
) -> list[Path]:
    ffmpeg = ffmpeg or shutil.which("ffmpeg")
    if ffmpeg is None:
        raise KeyframePreviewError("ffmpeg not found on PATH; install FFmpeg and retry.")

    try:
        formats = storyboard["export"]["formats"]
        dimensions = {
            "vertical": (
                int(formats["vertical"]["width"]),
                int(formats["vertical"]["height"]),
            ),
            "horizontal": (
                int(formats["horizontal"]["width"]),
                int(formats["horizontal"]["height"]),
            ),
        }
    except (KeyError, TypeError, ValueError) as exc:
        raise KeyframePreviewError(
            "Storyboard export formats must define vertical and horizontal dimensions."
        ) from exc

    sources = _source_images(keyframe_dir)
    if not sources:
        raise KeyframePreviewError(
            f"No character or shot keyframes found under {keyframe_dir}."
        )

    results = []
    for source in sources:
        relative = source.relative_to(keyframe_dir)
        target_directory = output_dir / relative.parent
        target_directory.mkdir(parents=True, exist_ok=True)
        for aspect, (width, height) in dimensions.items():
            target = target_directory / f"{source.stem}_{aspect}.jpg"
            command = [
                ffmpeg,
                "-hide_banner",
                "-y",
                "-i",
                str(source),
                "-vf",
                _crop_filter(width, height),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(target),
            ]
            run_command(
                command,
                stage=f"keyframe_preview.{aspect}",
                output_path=target,
                log_path=log_path,
            )
            if not target.is_file():
                raise KeyframePreviewError(
                    f"FFmpeg completed without creating preview {target}."
                )
            results.append(target)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Create centered 9:16 and 16:9 previews of existing keyframes"
    )
    args = parser.parse_args(argv)
    try:
        storyboard = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
        results = create_previews(storyboard)
    except (
        OSError,
        json.JSONDecodeError,
        KeyframePreviewError,
        MediaCommandError,
    ) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    for path in results:
        print(path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
