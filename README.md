# Heritage Short Pipeline

This repository is a clean, reproducible foundation for producing a 60-90 second narrated heritage short. It validates a central storyboard, plans five independent production stages, and records dependency-aware cache decisions.

The example is deliberately placeholder content and does not represent a real story, likeness, or consent record.

## Five stages

1. **keyframes** - still image asset for each shot
2. **motion** - moving shot associated with its shot ID
3. **music** - original instrumental score
4. **narration** - selected-language narration and English subtitle text
5. **assembly** - FFmpeg foundation for vertical 9:16 and horizontal 16:9 exports

## Installation

Requires Python 3.10+ and optionally FFmpeg.

```bash
cd video-generation-pipeline
python -m venv .venv
# Windows:
.venv\Scripts\activate
python -m pip install -e ".[dev]"
```

For a Unix shell, activate with `source .venv/bin/activate`.

Copy `storyboard.example.json` to `storyboard.json` only when starting from the placeholder example. Copy `.env.example` to the root `.env` for local settings and secrets:

```powershell
Copy-Item .env.example .env
```

Keep `.env` local; it is ignored by Git. Leave API key entries empty unless you have configured a corresponding provider adapter. Never add keys to source files, logs, tests, or committed documentation.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `DRY_RUN` | `true` | Prevent provider calls and FFmpeg writes |
| `STORYBOARD_PATH` | `storyboard.json` | Storyboard location |
| `OUTPUTS_DIR` | `outputs` | Generated asset location |
| `RUNS_LOG` | `runs.jsonl` | Optional real invocation evidence |
| `IMAGE_PROVIDER` | `mock` | Image provider name |
| `VIDEO_PROVIDER` | `mock` | Video provider name |
| `MUSIC_PROVIDER` | `mock` | Music provider name |
| `NARRATION_PROVIDER` | `mock` | Narration provider name |

The application loads `.env` through `python-dotenv` in its existing configuration loader. Only the local `mock` provider is implemented. Real provider names produce a clear `ProviderNotConfigured` error; setting an API key does not enable an integration or make provider calls.

| Expected environment variable | Intended stage |
|---|---|
| `IMAGE_API_KEY` | Image/keyframe provider |
| `VIDEO_API_KEY` | Video/motion provider |
| `MUSIC_API_KEY` | Music provider |
| `NARRATION_API_KEY` | Narration/voice provider |

These are reserved stage-level names for future adapters, not credentials for any currently implemented vendor. No provider-specific key names or integrations are established in this repository; an adapter must document and read the appropriate credential from the environment, never hardcode it. If an adapter requires a different or shared credential, update this table and `.env.example` to match that provider's documented configuration.

## Dry run

```bash
python -m heritage_pipeline run --dry-run
make dry-run
```

Dry run validates and plans all stages without provider calls or FFmpeg writes.

## Full run

```bash
python -m heritage_pipeline run --stage all
```

Set `DRY_RUN=false` and configure a provider implementation before running outside mock mode. No real providers are shipped.

## Selective stages and regeneration

```bash
python -m heritage_pipeline run --stage keyframes --dry-run
python -m heritage_pipeline run --stage motion --dry-run
python -m heritage_pipeline run --stage music --dry-run
python -m heritage_pipeline run --stage narration --dry-run
python -m heritage_pipeline run --stage assembly --dry-run
python -m heritage_pipeline run --stage all --dry-run

# Re-run assets for one shot (dry-run is a safe example)
python -m heritage_pipeline run --stage keyframes --shot SHOT01 --dry-run

# Ignore valid cache entries for the selected stage
python -m heritage_pipeline run --stage narration --force --dry-run
```

## Storyboard format

The formal contract is [`schemas/storyboard.schema.json`](schemas/storyboard.schema.json). It requires project metadata, characters, instrumental music instructions, ordered shots, and export settings.

Semantic validation additionally requires:

- shot total duration of 60-90 seconds
- unique shot IDs
- valid character references
- narration and English subtitle text
- exact 1080x1920 and 1920x1080 exports
- consent records for real-person likenesses or voices

### Current storyboard status

`storyboard.json` (“The Fingerprint of the Scar”) passed the existing validation and dry-run checks and is approved for the next production stage as a fictional, non-identifiable portrayal. Its ten shots total 80 seconds; the four-second end card brings the runtime to 84 seconds. This approval does not claim consent or approve a later identifiable portrayal. The current pipeline has no real provider integrations, so this is not approval to generate media through this repository.

## Outputs

```text
outputs/
  keyframes/
  shots/
  music/
  narration/
  final/
  cache/manifest.json
runs.jsonl
```

Mock output is test/local evidence only. Assembly currently refuses the default storyboard's enabled narration, subtitles, and end card rather than silently omitting those elements. It does not claim to render those features.

## Testing

```bash
python -m pytest -q
```

## Provider smoke tests

These scripts make only the documented smoke requests; they do not implement or run pipeline stages. Install their dependencies with `python -m pip install -r requirements.txt`. Create the root `.env` from `.env.example` and fill credentials locally. The smoke runner checks for required credentials before making requests; do not paste credentials into chat or source files.

```powershell
Copy-Item .env.example .env
python -m scripts.smoke_all
```

Each successful or failed provider request appends a redacted JSON record to `runs.jsonl`. Output media is written under `outputs/smoke/`, which is Git-ignored. The smoke models are:

- Gemini text: `gemini-3.8-flash`
- Gemini TTS: `gemini-3.8-flash-tts` (Amharic first, then English)
- Cloudflare image: `@cf/black-forest-labs/flux-1-schnell`

Google's current TTS documentation lists both Amharic and English as supported. The unary TTS response is WAV. Gemini free-tier prices are listed as free of charge for these model calls, but project eligibility and remaining quota are account-specific. See the [Gemini 3.8 Flash model page](https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash), [TTS guide](https://ai.google.dev/gemini-api/docs/speech-generation), and [API key guide](https://ai.google.dev/gemini-api/docs/api-key).

Cloudflare states: “Our free allocation allows anyone to use a total of 10,000 Neurons per day at no charge.” This allowance is shared by Workers AI requests and resets daily at 00:00 UTC. The FLUX model is priced in Neurons, so this does not establish that an individual account has remaining free allocation. See the [FLUX model page](https://developers.cloudflare.com/workers-ai/models/flux-1-schnell/), [pricing page](https://developers.cloudflare.com/workers-ai/platform/pricing/), and [REST API guide](https://developers.cloudflare.com/workers-ai/get-started/rest-api/).

### Kaggle GPU probe

The official [Kaggle CLI](https://github.com/Kaggle/kaggle-api/blob/main/docs/kernels.md) can push and run notebooks; see its [kernel metadata format](https://github.com/Kaggle/kaggle-api/blob/main/docs/kernels_metadata.md). The supplied notebook reports the assigned GPU model, VRAM, and free disk space; it does not load or run Wan 2.2. With the Kaggle CLI installed (Python 3.11+), a local `.env` containing `KAGGLE_API_TOKEN`, and your own Kaggle kernel ID and title, run:

```powershell
python -m scripts.run_kaggle_gpu_probe --kernel-id YOUR_USERNAME/gpu-environment-probe --title "GPU Environment Probe"
```

The script submits the notebook privately with GPU enabled. Check the run using the printed `kaggle kernels status` command, then download `gpu_probe.json` using the printed `kaggle kernels output` command. The probe notebook is [`notebooks/kaggle_gpu_probe/gpu_probe.ipynb`](notebooks/kaggle_gpu_probe/gpu_probe.ipynb).

See [ARCHITECTURE.md](ARCHITECTURE.md), [DESIGN.md](DESIGN.md), [EXPERIMENTS.md](EXPERIMENTS.md), [FAILURES.md](FAILURES.md), [COSTS.md](COSTS.md), and [ETHICS.md](ETHICS.md).
