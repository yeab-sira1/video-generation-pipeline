.PHONY: dry-run test install

install:
	python -m pip install -e ".[dev]"

dry-run:
	python -m heritage_pipeline run --dry-run

test:
	python -m pytest -q
