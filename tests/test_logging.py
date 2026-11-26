import json
import math

from heritage_pipeline.core.run_logger import RunLogger, redact
from heritage_pipeline.providers.base import Provider
from heritage_pipeline.providers.execution import execute_provider


def test_jsonl_logging(tmp_path):
    logger = RunLogger(tmp_path / "runs.jsonl")
    logger.record({
        "stage": "keyframes",
        "asset": "S1",
        "provider": "mock",
        "model": "unknown",
        "status": "success",
    })
    lines = (tmp_path / "runs.jsonl").read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[0])
    assert record["stage"] == "keyframes"
    assert "timestamp" in record


def test_secret_redaction():
    value = {
        "api_key": "abc",
        "nested": {"token": "def"},
        "prompt": "visible Bearer my-secret-token",
    }
    redacted = redact(value)
    assert redacted["api_key"] == "[REDACTED]"
    assert redacted["nested"]["token"] == "[REDACTED]"
    assert redacted["prompt"] == "visible [REDACTED]"


class ExternalFixtureProvider(Provider):
    name = "fixture-external"
    model_id = "fixture-model"

    def __init__(self, failures=0):
        self.failures = failures
        self.calls = 0

    @property
    def generation_parameters(self):
        return {"quality": "standard"}

    def generate(self, parameters, target):
        self.calls += 1
        if self.calls <= self.failures:
            raise RuntimeError("controlled failure")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"fixture")
        return target


def read_records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_external_retries_are_logged_individually_and_cost_unknown(tmp_path):
    path = tmp_path / "runs.jsonl"
    provider = ExternalFixtureProvider(failures=1)
    execute_provider(
        provider,
        {"prompt": "sample", "seed": 9},
        tmp_path / "asset.bin",
        "keyframes",
        "shot_01",
        RunLogger(path),
        attempts=2,
        retry_delay_s=0,
    )
    records = read_records(path)
    assert [record["status"] for record in records] == ["failed", "success"]
    assert [record["retry_attempt"] for record in records] == [1, 2]
    assert all(record["cost"] is None for record in records)
    assert all(record["currency"] is None for record in records)
    assert all(record["seed"] == 9 for record in records)
    assert all(record["model"] == "fixture-model" for record in records)


def test_terminal_external_failure_is_logged(tmp_path):
    path = tmp_path / "runs.jsonl"
    provider = ExternalFixtureProvider(failures=4)
    try:
        execute_provider(
            provider,
            {"prompt": "sample"},
            tmp_path / "asset.bin",
            "motion",
            "shot_02",
            RunLogger(path),
            attempts=2,
            retry_delay_s=0,
        )
    except RuntimeError as exc:
        assert "controlled failure" in str(exc)
    else:
        raise AssertionError("Expected the provider failure to propagate")
    records = read_records(path)
    assert [record["status"] for record in records] == ["failed", "failed"]
    assert records[-1]["error"] == "RuntimeError: controlled failure"


def test_mock_operations_are_not_logged(tmp_path):
    from heritage_pipeline.providers.mock import MockProvider

    path = tmp_path / "runs.jsonl"
    execute_provider(
        MockProvider(),
        {"prompt": "local marker"},
        tmp_path / "mock.bin",
        "keyframes",
        "shot_01",
        RunLogger(path),
    )
    assert not path.exists()


def test_jsonl_writer_rejects_non_json_nan(tmp_path):
    path = tmp_path / "runs.jsonl"
    try:
        RunLogger(path).record({"latency_ms": math.nan})
    except ValueError:
        pass
    else:
        raise AssertionError("Non-standard NaN must not be written to JSONL")
    assert not path.exists() or path.read_text(encoding="utf-8") == ""
