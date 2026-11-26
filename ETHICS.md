# Ethics

## Consent record

<a id="consent-father-story-and-ai-depiction"></a>
### Father: story and fictional AI depiction

The father has agreed to his story being told and shown publicly, including AI-generated character depictions of him at age 15 and in the present, with bilateral temple scars. The visuals are generated character depictions, not real-person photographs or scanned likenesses.

| Field | Status |
|---|---|
| How consent was given | Verbal discussion by phone, covering the public story and the AI-generated character depictions described above |
| When consent was given | 2026-11-25 |
| Who documented the consent | not recorded |
| Where the private record is kept | not recorded |

Keep the private record outside this repository. Do not extend this consent beyond the story and depiction scope stated here.

<a id="consent-narrator-ai-vo-and-depiction"></a>
### Narrator: fictional AI voice and depiction

The author agrees to be represented by the fictional AI character `SON_PRESENT` and by synthetic Amharic narration using Gemini 3.8 Flash TTS. The character is AI-generated, not a real-person photograph or live-action recording. Narration uses a stock voice; it does not clone or imitate the author's voice.

| Field | Status |
|---|---|
| How consent was given | Dated self-declaration in this file, authorizing the stated character depiction and synthetic narration |
| When consent was given | 2026-11-26 |

## Voice

Narration uses a Gemini TTS stock voice. No real person's voice is cloned or imitated.

## Characters

Character images and video shots are AI-generated depictions based on the storyboard and confirmed story details. They are not real-person photographs or scanned likenesses. The traditional healer is a fictional character. No real-person voice is cloned or imitated.

No real-person photographs, character reference images, voice recordings, or voice samples are generation inputs. Character appearance and voice are generated from the storyboard descriptions.

No unconsented real people are depicted or voiced. Synthetic audio/SFX and AI-generated characters are used throughout; do not introduce identifiable real individuals without documented consent.

## Licences

| Model | Used for | Licence | Source checked |
|---|---|---|---|
| Gemini 3.8 Flash | Text generation and pipeline research | Hosted service governed by Google Gemini API terms; no standalone open-model licence is published. **VERIFY** current terms for the intended use before further calls or publication. | [Gemini API Additional Terms](https://ai.google.dev/gemini-api/terms) |
| Gemini TTS | Stock-voice Amharic and English narration | Hosted service governed by Google Gemini API terms, not an open-model licence; no real-person voice-cloning licence is used. **VERIFY** current TTS and output-use terms before publication. | [Gemini API Additional Terms](https://ai.google.dev/gemini-api/terms), [speech generation documentation](https://ai.google.dev/gemini-api/docs/speech-generation) |
| FLUX.1 schnell on Cloudflare | Synthetic keyframe and image generation | Model weights are Apache-2.0; hosted use is also subject to Cloudflare and BFL terms. **VERIFY** applicable hosted-service, output, and attribution terms before publication. | [Cloudflare model page](https://developers.cloudflare.com/workers-ai/models/flux-1-schnell/), [FLUX.1 schnell model card](https://huggingface.co/black-forest-labs/FLUX.1-schnell), [BFL terms](https://bfl.ai/legal/terms-of-service) |
| ACE-Step 1.5 | Planned music generation; no candidate generated | Repository licence is MIT. **VERIFY** the exact checkpoint/weights and output terms before use; no ACE-Step output is included. | [ACE-Step 1.5 repository](https://github.com/ace-step/ACE-Step-1.5), [LICENSE](https://raw.githubusercontent.com/ace-step/ACE-Step-1.5/main/LICENSE) |
| Wan 2.2 | Planned moving-shot generation; not used | Repository licence is Apache-2.0. **VERIFY** the exact checkpoint and terms before use. | [Wan2.2 repository](https://github.com/Wan-Video/Wan2.2), [LICENSE.txt](https://github.com/Wan-Video/Wan2.2/blob/main/LICENSE.txt) |
| FFmpeg | Final assembly and media processing | LGPL-2.1-or-later; GPL-2-or-later may apply when GPL components are included. **VERIFY** the installed build configuration before redistribution. | [FFmpeg licensing](https://ffmpeg.org/legal.html) |

Before publication, record the exact provider/model version and applicable terms used for each generated asset. Resolve every **VERIFY** item from current official documentation; inspect the installed FFmpeg build with `ffmpeg -version`.

## Labelling plan

- Burn in the exact storyboard AI-disclosure end card for its configured 4 seconds.
- Switch on the platform AI-generated-content label when posting.
- Leave watermarks and provenance metadata intact.

## Private data

Keep the father's full name and exact home location out of prompts sent to free endpoints. This restriction is because some providers may train on submitted inputs.
