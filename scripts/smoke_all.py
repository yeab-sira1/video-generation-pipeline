import time
import os
from typing import Callable

from dotenv import load_dotenv

from scripts.smoke_cloudflare_image import run as run_cloudflare_image
from scripts.smoke_gemini_text import run as run_gemini_text
from scripts.smoke_gemini_tts import run as run_gemini_tts
from pipeline.log import redact


PROVIDERS: tuple[tuple[str, Callable[[], float]], ...] = (
    ("Gemini text", run_gemini_text),
    ("Gemini TTS", run_gemini_tts),
    ("Cloudflare image", run_cloudflare_image),
)


def main() -> int:
    load_dotenv()
    results: list[tuple[str, str, float, str | None]] = []
    for provider, run in PROVIDERS:
        started = time.perf_counter()
        try:
            run()
        except Exception as exc:
            secrets = (
                os.getenv("GEMINI_API_KEY", ""),
                os.getenv("CLOUDFLARE_API_TOKEN", ""),
                os.getenv("CLOUDFLARE_ACCOUNT_ID", ""),
                os.getenv("KAGGLE_API_TOKEN", ""),
            )
            message = redact(str(exc), secrets)
            status = (
                "blocked"
                if message.startswith("Missing required environment variable")
                else "error"
            )
            results.append((provider, status, time.perf_counter() - started, message))
        else:
            results.append((provider, "ok", time.perf_counter() - started, None))

    print(f"{'Provider':<20} {'Status':<10} {'Latency (s)':>12}")
    print("-" * 44)
    for provider, status, latency, error in results:
        print(f"{provider:<20} {status:<10} {latency:>12.2f}")
        if error:
            print(f"  Error: {error}")
    return 0 if all(status == "ok" for _, status, _, _ in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
