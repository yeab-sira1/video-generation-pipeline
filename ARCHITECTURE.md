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

When `music.enabled` is false and `music.selected_path` is null, the assembler renders without music. Otherwise it uses `music.selected_path` when set; a missing configured file is an error. If no path is selected while music remains enabled, it checks `outputs/music/music.wav`, then the clearly named placeholder bed. Music is disabled in the current storyboard because no score is available.

## Music generation

`notebooks/music_colab.ipynb` describes the intended generation of three 60-second ACE-Step 1.5 candidates from storyboard music cues and saving each result with metadata to Drive. Colab never connected, so ACE-Step was never run and no ACE-Step output exists. The notebook defaults to generation disabled and does not make Gemini or Cloudflare calls.

Chosen character portraits are tracked in `keyframe_selections.json`. The FLUX REST input schema accepts prompt and steps, but not seeds or reference-image input; seed reproducibility and image conditioning are unsupported. Generated shot continuity is therefore guided by the storyboard character wording. `python -m pipeline.keyframe_preview` creates local centered crops for both storyboard aspect ratios under `outputs/keyframes/previews/`.

## Separate orchestration scaffold

`heritage_pipeline` is a separate dry-run and mock-provider planning framework. Its assembly stage is not the local FFmpeg film renderer; use `python -m pipeline.assemble` for the latter.
