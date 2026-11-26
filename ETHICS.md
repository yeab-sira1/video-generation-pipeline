# Ethics

## Consent record

<a id="consent-father-story-and-ai-depiction"></a>
### Father: story and fictional AI depiction

The father has agreed to his story being told and shown publicly, including through a fictional AI character representing the story. This does not authorize an identifiable likeness or voice reproduction. No real person's likeness or voice is used.

| Field | Status |
|---|---|
| How consent was given | [TO BE FILLED BY USER] |
| When consent was given | [TO BE FILLED BY USER] |

Keep any private consent record outside this repository.

<a id="consent-narrator-ai-vo-and-depiction"></a>
### Narrator: fictional AI voice and depiction

The author agrees to be represented by a fictional AI character. No real person's likeness or voice is used. Narration uses a stock Gemini TTS voice; it does not clone or imitate the author's voice.

| Field | Status |
|---|---|
| How consent was given | [TO BE FILLED BY USER] |
| When consent was given | [TO BE FILLED BY USER] |

## Voice

Narration uses a Gemini TTS stock voice. No real person's voice is cloned or imitated.

## Characters

Character images and video shots are fictional, AI-generated people. No real person's likeness is intended. The story is inspired by a real family experience, but inspiration does not make a synthetic character an identifiable portrayal.

No real-person photographs, character reference images, voice recordings, or voice samples are generation inputs. Character appearance and voice are generated from the storyboard descriptions.

The traditional healer is a fictional character.

## Licences

| Model | Used for | Licence | Source checked |
|---|---|---|---|
| Gemini 3.8 Flash | Text generation and pipeline research | Google API and Gemini API terms govern use; the terms state that Google does not claim ownership of generated original content; they do not publish a standalone open-model licence | [Gemini API Additional Terms](https://ai.google.dev/gemini-api/terms) |
| Gemini TTS | Stock-voice Amharic and English narration | Google API and Gemini API terms govern use; no voice-cloning licence or real-person voice licence applies | [Gemini API Additional Terms](https://ai.google.dev/gemini-api/terms), [speech generation documentation](https://ai.google.dev/gemini-api/docs/speech-generation) |
| FLUX.1 schnell on Cloudflare | Synthetic keyframe and image generation | FLUX.1 schnell model: Apache-2.0; Cloudflare-hosted use is also subject to the BFL terms linked from its model page | [Cloudflare model page](https://developers.cloudflare.com/workers-ai/models/flux-1-schnell/), [FLUX.1 schnell model card](https://huggingface.co/black-forest-labs/FLUX.1-schnell), [BFL terms](https://bfl.ai/legal/terms-of-service) |
| Wan 2.2 | Future moving-shot generation | Apache-2.0 | [Wan2.2 repository](https://github.com/Wan-Video/Wan2.2), [LICENSE.txt](https://github.com/Wan-Video/Wan2.2/blob/main/LICENSE.txt) |
| ACE-Step 1.5 | Future music generation | MIT | [ACE-Step 1.5 repository](https://github.com/ace-step/ACE-Step-1.5), [LICENSE](https://raw.githubusercontent.com/ace-step/ACE-Step-1.5/main/LICENSE) |
| FFmpeg | Final assembly and media processing | LGPL-2.1-or-later or GPL-2-or-later when GPL parts are used; the exact build configuration determines applicability | [FFmpeg licensing](https://ffmpeg.org/legal.html) |

Before publication, record the exact provider/model version and the applicable terms used for each generated asset. [UNVERIFIED] items must be resolved from current official documentation before generation or release.

## Labelling plan

- Place the AI end card in the film for 2-3 seconds.
- Switch on the platform AI-generated-content label when posting.
- Leave watermarks and provenance metadata intact.

## Private data

Keep the father's full name and exact home location out of prompts sent to free endpoints. This restriction is because some providers may train on submitted inputs.
