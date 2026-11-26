import subprocess
import time
from pathlib import Path
from typing import Sequence

from .log import RUNS_LOG, append_call


class MediaCommandError(RuntimeError):
    pass


def run_command(
    command: Sequence[str],
    *,
    stage: str,
    output_path: Path | None = None,
    log_path: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    argv = [str(argument) for argument in command]
    started = time.perf_counter()
    executable = Path(argv[0]).name.lower() if argv else "unknown"
    provider = "local_ffprobe" if "ffprobe" in executable else "local_ffmpeg"

    try:
        result = subprocess.run(
            argv,
            capture_output=True,
            check=False,
            encoding="utf-8",
            errors="replace",
            text=True,
        )
    except OSError as exc:
        elapsed = time.perf_counter() - started
        append_call(
            stage=stage,
            provider=provider,
            model=executable,
            params={"argv": argv},
            seed=None,
            latency_seconds=elapsed,
            status="error",
            error=str(exc),
            cost_note="local media processing; no API costs",
            output_path=str(output_path) if output_path else None,
            log_path=log_path or RUNS_LOG,
        )
        raise MediaCommandError(f"{executable} could not run: {exc}") from exc

    elapsed = time.perf_counter() - started
    details = "\n".join(
        part.strip() for part in (result.stderr, result.stdout) if part and part.strip()
    )
    if result.returncode:
        error = details or "no command output"
        append_call(
            stage=stage,
            provider=provider,
            model=executable,
            params={"argv": argv},
            seed=None,
            latency_seconds=elapsed,
            status="error",
            error=error,
            cost_note="local media processing; no API costs",
            output_path=str(output_path) if output_path else None,
            log_path=log_path or RUNS_LOG,
        )
        raise MediaCommandError(
            f"{executable} failed with exit code {result.returncode}: {error}"
        )

    append_call(
        stage=stage,
        provider=provider,
        model=executable,
        params={"argv": argv},
        seed=None,
        latency_seconds=elapsed,
        status="ok",
        error=None,
        cost_note="local media processing; no API costs",
        output_path=str(output_path) if output_path else None,
        log_path=log_path or RUNS_LOG,
    )
    return result


def create_placeholder_music(
    ffmpeg: str,
    duration: float,
    output_path: Path,
    *,
    stage: str,
    log_path: Path | None = None,
) -> Path:
    if duration <= 0:
        raise ValueError("Placeholder music duration must be positive.")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    command = [ffmpeg, "-hide_banner", "-y"]
    for frequency in (55, 73, 110):
        command.extend(
            [
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency={frequency}:sample_rate=48000:duration={duration:.6f}",
            ]
        )
    command.extend(
        [
            "-filter_complex",
            "[0:a][1:a][2:a]amix=inputs=3:normalize=0,volume=0.1,lowpass=f=160[out]",
            "-map",
            "[out]",
            "-c:a",
            "pcm_s16le",
            str(output_path),
        ]
    )
    run_command(
        command,
        stage=stage,
        output_path=output_path,
        log_path=log_path,
    )
    return output_path
