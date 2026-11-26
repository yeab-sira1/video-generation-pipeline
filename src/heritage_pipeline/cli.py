import argparse
import logging
import os

from .config import load_config
from .orchestrator import run_pipeline
from .validation import StoryboardValidationError, load_and_validate


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="heritage_pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Run selected production stages")
    run.add_argument(
        "--stage",
        choices=["keyframes", "motion", "music", "narration", "assembly", "all"],
        default="all",
    )
    run.add_argument("--dry-run", action="store_true", help="Validate and plan without provider calls")
    run.add_argument("--force", action="store_true", help="Force regeneration of selected assets")
    run.add_argument("--shot", help="Regenerate assets for one shot ID")
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = build_parser().parse_args(argv)
    if args.command != "run":
        return 2

    config = load_config(dry_run_override=args.dry_run)
    try:
        storyboard = load_and_validate(config.storyboard_path)
    except FileNotFoundError as exc:
        raise SystemExit(
            f"Storyboard not found: {config.storyboard_path}. "
            "Copy storyboard.example.json to storyboard.json."
        ) from exc
    except StoryboardValidationError as exc:
        raise SystemExit(str(exc)) from exc

    providers = {
        "image": os.getenv("IMAGE_PROVIDER", "mock"),
        "video": os.getenv("VIDEO_PROVIDER", "mock"),
        "music": os.getenv("MUSIC_PROVIDER", "mock"),
        "narration": os.getenv("NARRATION_PROVIDER", "mock"),
    }
    try:
        run_pipeline(
            storyboard,
            config.outputs_dir,
            config.runs_log,
            config.dry_run,
            args.stage,
            force=args.force,
            shot_id=args.shot,
            provider_names=providers,
        )
    except (RuntimeError, ValueError, FileNotFoundError) as exc:
        raise SystemExit(str(exc)) from exc
    return 0
