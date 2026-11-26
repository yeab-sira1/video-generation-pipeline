from heritage_pipeline.cli import build_parser


def test_cli_stage_choices():
    parser = build_parser()
    args = parser.parse_args(["run", "--stage", "narration", "--shot", "S1"])
    assert args.stage == "narration"
    assert args.shot == "S1"
    assert args.dry_run is False


def test_cli_force_and_dry_run():
    parser = build_parser()
    args = parser.parse_args(["run", "--dry-run", "--force"])
    assert args.dry_run is True
    assert args.force is True
