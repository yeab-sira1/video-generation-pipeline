# Architecture

## Local production pipeline

- `storyboard.json` is the project input; `python -m pipeline.validate storyboard.json` checks its schema and semantic constraints.
- `pipeline/narration.py` creates cached per-shot narration, and `pipeline/radio_cut.py` measures and assembles the radio cut.
- `pipeline/keyframes.py` is the provider-backed image generation entry point. Generated files and provenance are kept under `outputs/keyframes/`.
- `pipeline/shots.py` turns each keyframe into cached 24 fps Ken Burns clips. Real-only rendering preflights all requested keyframes; placeholder frames require the explicit `--placeholders` option.
- `pipeline/assemble.py` joins clips, narration, subtitles, music, and the AI disclosure end card into vertical and horizontal MP4 exports. It uses FFmpeg and ffprobe locally, without provider calls.
- `pipeline/media.py` runs and logs FFmpeg/ffprobe commands; `pipeline/log.py` appends redacted provider and local-run records to `runs.jsonl`.

## Asset selection and caching

Shot clips are cached independently using the keyframe content and render settings, so a failed shot can be retried without rebuilding other clips. The normal assembly command refuses missing real keyframes and does not silently substitute placeholders.

The assembler first uses `music.selected_path` when it is set in `storyboard.json`; a missing configured file is an error. When that field is null or absent, it checks `outputs/music/music.wav`, then the clearly named placeholder bed. The current selected path points to the placeholder, not a chosen ACE-Step score.

## Music generation

`notebooks/music_colab.ipynb` prepares three 60-second ACE-Step 1.5 candidates from storyboard music cues. It saves results and per-attempt metadata to Drive. The notebook defaults to generation disabled and has not been run; it does not make Gemini or Cloudflare calls.

Chosen character portraits are tracked in `keyframe_selections.json`. The FLUX REST input schema accepts only prompt and steps, not reference-image input; generated shot continuity is therefore guided by the storyboard character wording. `python -m pipeline.keyframe_preview` creates local centered crops for both storyboard aspect ratios under `outputs/keyframes/previews/`.

## Separate orchestration scaffold

`heritage_pipeline` is a separate dry-run and mock-provider planning framework. Its assembly stage is not the local FFmpeg film renderer; use `python -m pipeline.assemble` for the latter.
