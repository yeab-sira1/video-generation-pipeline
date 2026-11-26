# Cost Record

The local run log confirms historical provider requests, but does not establish account billing, remaining free quota, or actual Cloudflare Neuron charges. Exact monetary cost is therefore **unknown**; do not infer that recorded requests were free.

| Date range | Provider/model | Recorded requests | Recorded outcome | Actual cost |
|---|---|---:|---|---|
| 2026-11-25 to 2026-11-26 | Gemini TTS (`gemini-3.8-flash-tts`) | 17 | 15 successful, 2 failed | Unknown; account pricing and billing were not checked. |
| 2026-11-25 to 2026-11-26 | Gemini text (`gemini-3.8-flash`) and voice catalog (`voices.list`) | 2 | 2 successful | Unknown; account pricing and billing were not checked. |
| 2026-11-25 to 2026-11-26 | Cloudflare Workers AI (`@cf/black-forest-labs/flux-1-schnell`) | 28 | 27 successful, 1 failed | Unknown; logged responses do not provide actual Neuron use or account billing. |
| 2026-11-26 | ACE-Step 1.5 | 0 recorded | No `candidate_log.jsonl` or candidate WAV found | No latency/GPU-minute data in the available logs; actual cost unknown. |

Evidence: `runs.jsonl` and the available `outputs/` files. No `candidate_log.jsonl` was found, so no music-candidate latency or GPU-minute values can be reported. The current task made no provider, Gemini, TTS, or GPU calls. No usage or cost is estimated. Local FFmpeg/ffprobe work is recorded separately and has no provider API cost.
