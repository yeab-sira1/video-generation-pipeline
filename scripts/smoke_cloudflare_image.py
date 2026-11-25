import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from dotenv import load_dotenv

from pipeline.log import append_call, redact


ROOT = Path(__file__).resolve().parents[1]
MODEL = "@cf/black-forest-labs/flux-1-schnell"
PROMPT = "A simple blue square centered on a plain white background."


def run() -> float:
    load_dotenv(ROOT / ".env")
    token = os.getenv("CLOUDFLARE_API_TOKEN")
    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID")
    missing = [
        name
        for name, value in (
            ("CLOUDFLARE_API_TOKEN", token),
            ("CLOUDFLARE_ACCOUNT_ID", account_id),
        )
        if not value
    ]
    if missing:
        raise RuntimeError(
            "Missing required environment variable(s): " + ", ".join(missing)
        )

    output = ROOT / "outputs" / "smoke" / "cloudflare-flux-1-schnell.jpg"
    endpoint = (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{account_id}/ai/run/{MODEL}"
    )
    body = json.dumps({"prompt": PROMPT}).encode("utf-8")
    request = urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    started = time.perf_counter()
    try:
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            response_body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"Cloudflare API HTTP {exc.code}: {response_body}"
            ) from exc

        if payload.get("success") is not True:
            raise RuntimeError(
                "Cloudflare API returned an unsuccessful response: "
                + json.dumps(payload.get("errors", payload), sort_keys=True)
            )
        image_data = payload.get("result", {}).get("image")
        if not image_data:
            raise RuntimeError("Cloudflare response contained no result.image")

        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(base64.b64decode(image_data, validate=True))
    except Exception as exc:
        latency = time.perf_counter() - started
        append_call(
            stage="smoke_image",
            provider="cloudflare_workers_ai",
            model=MODEL,
            params={"prompt": PROMPT},
            seed=None,
            latency_seconds=latency,
            status="error",
            error=str(exc),
            cost_note="free daily allocation exists; account usage unknown",
            output_path=None,
            secrets=(token, account_id),
        )
        raise

    latency = time.perf_counter() - started
    append_call(
        stage="smoke_image",
        provider="cloudflare_workers_ai",
        model=MODEL,
        params={"prompt": PROMPT},
        seed=None,
        latency_seconds=latency,
        status="ok",
        error=None,
        cost_note="free daily allocation exists; account usage unknown",
        output_path=str(output.relative_to(ROOT)),
        secrets=(token, account_id),
    )
    print(f"Image saved: {output.relative_to(ROOT)}")
    return latency


def main() -> int:
    try:
        run()
    except Exception as exc:
        secrets = (
            os.getenv("CLOUDFLARE_API_TOKEN", ""),
            os.getenv("CLOUDFLARE_ACCOUNT_ID", ""),
        )
        print(redact(str(exc), secrets), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
