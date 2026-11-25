import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai

from pipeline.log import append_call, redact


ROOT = Path(__file__).resolve().parents[1]
MODEL = "gemini-3.8-flash"
PROMPT = "Reply with exactly: smoke test ok."


def run() -> float:
    load_dotenv(ROOT / ".env")
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("Missing required environment variable: GEMINI_API_KEY")

    started = time.perf_counter()
    try:
        client = genai.Client(http_options={"api_version": "v1beta"})
        response = client.interactions.create(model=MODEL, input=PROMPT)
        output = response.output_text
        if not output:
            raise RuntimeError("Gemini text response contained no output text")
    except Exception as exc:
        latency = time.perf_counter() - started
        append_call(
            stage="smoke_text",
            provider="gemini",
            model=MODEL,
            params={"input": PROMPT},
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
    append_call(
        stage="smoke_text",
        provider="gemini",
        model=MODEL,
        params={"input": PROMPT},
        seed=None,
        latency_seconds=latency,
        status="ok",
        error=None,
        cost_note="free-tier listed; project quota and eligibility unverified",
        output_path=None,
        secrets=(api_key,),
    )
    print(output)
    return latency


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
