import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks" / "kaggle_gpu_probe" / "gpu_probe.ipynb"
REQUIRED_METADATA = {
    "language": "python",
    "kernel_type": "notebook",
    "is_private": "true",
    "enable_gpu": "true",
    "enable_internet": "false",
    "machine_shape": "",
    "dataset_sources": [],
    "competition_sources": [],
    "kernel_sources": [],
    "model_sources": [],
}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Submit the GPU resource probe notebook to Kaggle."
    )
    parser.add_argument(
        "--kernel-id",
        required=True,
        help="Your Kaggle owner/slug, for example YOUR_USERNAME/gpu-environment-probe",
    )
    parser.add_argument("--title", required=True, help="Kaggle notebook title")
    args = parser.parse_args()

    if args.kernel_id.count("/") != 1 or any(not part for part in args.kernel_id.split("/")):
        parser.error("--kernel-id must be in owner/slug form")
    if not NOTEBOOK.is_file():
        raise FileNotFoundError(f"Probe notebook not found: {NOTEBOOK}")

    load_dotenv(ROOT / ".env")
    if not os.getenv("KAGGLE_API_TOKEN"):
        raise RuntimeError(
            "Missing required environment variable: KAGGLE_API_TOKEN"
        )

    kaggle = shutil.which("kaggle")
    if not kaggle:
        raise RuntimeError(
            "Kaggle CLI is not installed; install requirements.txt with Python 3.11+"
        )

    metadata = {
        "id": args.kernel_id,
        "title": args.title,
        "code_file": NOTEBOOK.name,
        **REQUIRED_METADATA,
    }
    with tempfile.TemporaryDirectory(prefix="kaggle-gpu-probe-") as directory:
        submission = Path(directory)
        shutil.copy2(NOTEBOOK, submission / NOTEBOOK.name)
        (submission / "kernel-metadata.json").write_text(
            json.dumps(metadata, indent=2),
            encoding="utf-8",
        )
        result = subprocess.run(
            [kaggle, "kernels", "push", "-p", str(submission)],
            capture_output=True,
            text=True,
            check=False,
        )

    token = os.getenv("KAGGLE_API_TOKEN", "")
    stdout = result.stdout.replace(token, "[REDACTED]") if token else result.stdout
    stderr = result.stderr.replace(token, "[REDACTED]") if token else result.stderr
    if stdout:
        print(stdout, end="")
    if result.returncode:
        if stderr:
            print(stderr, file=sys.stderr, end="")
        raise RuntimeError(f"kaggle kernels push failed with exit code {result.returncode}")

    print(f"Submitted {args.kernel_id}. Check it with: kaggle kernels status {args.kernel_id}")
    print(
        "After it completes, retrieve gpu_probe.json with: "
        f"kaggle kernels output {args.kernel_id} -p outputs/smoke/kaggle"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
