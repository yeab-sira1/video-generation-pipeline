import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    storyboard_path: Path
    outputs_dir: Path
    runs_log: Path
    dry_run: bool
    image_provider: str
    video_provider: str
    music_provider: str
    narration_provider: str


def load_config(dry_run_override: bool = False) -> Config:
    load_dotenv()
    env_dry = os.getenv("DRY_RUN", "true").lower() in {"1", "true", "yes"}
    base = Path(__file__).resolve().parents[2]
    storyboard_path = Path(os.getenv("STORYBOARD_PATH", "storyboard.json"))
    if "STORYBOARD_PATH" not in os.environ and not storyboard_path.exists():
        storyboard_path = base / "storyboard.example.json"
    return Config(
        storyboard_path=storyboard_path,
        outputs_dir=Path(os.getenv("OUTPUTS_DIR", str(base / "outputs"))),
        runs_log=Path(os.getenv("RUNS_LOG", str(base / "runs.jsonl"))),
        dry_run=dry_run_override or env_dry,
        image_provider=os.getenv("IMAGE_PROVIDER", "mock"),
        video_provider=os.getenv("VIDEO_PROVIDER", "mock"),
        music_provider=os.getenv("MUSIC_PROVIDER", "mock"),
        narration_provider=os.getenv("NARRATION_PROVIDER", "mock"),
    )
