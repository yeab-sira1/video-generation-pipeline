import base64
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai

from pipeline.log import append_call, redact


ROOT = Path(__file__).resolve().parents[1]
MODEL = "gemini-3.8-flash-tts"
VOICE = "Kore"
UTTERANCES = (
    ("Amharic", "amharic", "ሰላም፣ ይህ የድምፅ ሙከራ ነው።"),
    ("English", "english", "Hello, this is a voice test."),
)


def run() -> float:
    load_dotenv(ROOT / ".env")
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("Missing required environment variable: GEMINI_API_KEY")

    client = genai.Client(http_options={"api_version": "v1beta"})
    total_latency = 0.0
    for language, language_slug, sentence in UTTERANCES:
        output = ROOT / "outputs" / "smoke" / f"gemini-tts-{language_slug}.wav"
        request = {
            "model": MODEL,
            "input": [
                {
                    "type": "user_input",
                    "content": [
                        {
                            "type": "text",
                            "text": sentence,
                            "annotations": [
                                {
                                    "type": "speech_metadata",
                                    "style": "clear, neutral narration",
                                }
                            ],
                        }
                    ],
                }
            ],
            "response_format": {"type": "audio"},
            "generation_config": {"speech_config": [{"voice": VOICE}]},
        }
        started = time.perf_counter()
        try:
            response = client.interactions.create(
                model=MODEL,
                input=request["input"],
                response_format=request["response_format"],
                generation_config=request["generation_config"],
            )
            audio_data = response.output_audio.data
            if not audio_data:
                raise RuntimeError(f"Gemini returned no {language} audio data")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(base64.b64decode(audio_data, validate=True))
        except Exception as exc:
            latency = time.perf_counter() - started
            total_latency += latency
            append_call(
                stage="smoke_tts",
                provider="gemini",
                model=MODEL,
                params={
                    "language": language,
                    "input": sentence,
                    "voice": VOICE,
                    "response_format": request["response_format"],
                    "generation_config": request["generation_config"],
                },
                seed=None,
                latency_seconds=latency,
                status="error",
                error=str(exc),
                cost_note="free-tier listed; project quota and eligibility unverified",
                output_path=None,
                secrets=(api_key,),
            )
            raise

        latency = time.perf_counter() - started
        total_latency += latency
        append_call(
            stage="smoke_tts",
            provider="gemini",
            model=MODEL,
            params={
                "language": language,
                "input": sentence,
                "voice": VOICE,
                "response_format": request["response_format"],
                "generation_config": request["generation_config"],
            },
            seed=None,
            latency_seconds=latency,
            status="ok",
            error=None,
            cost_note="free-tier listed; project quota and eligibility unverified",
            output_path=str(output.relative_to(ROOT)),
            secrets=(api_key,),
        )
        print(f"{language} TTS succeeded: {output.relative_to(ROOT)}")

    return total_latency


def main() -> int:
    try:
        run()
    except Exception as exc:
        secret = os.getenv("GEMINI_API_KEY", "")
        print(redact(str(exc), (secret,)), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
