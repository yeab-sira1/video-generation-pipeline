import json

from pipeline.log import append_call


def test_append_call_writes_required_fields_and_utc_timestamp(tmp_path):
    log_path = tmp_path / "runs.jsonl"
    append_call(
        stage="smoke_text",
        provider="gemini",
        model="gemini-3.8-flash",
        params={"input": "tiny prompt"},
        seed=None,
        latency_seconds=0.25,
        status="ok",
        error=None,
        cost_note="unknown",
        output_path=None,
        log_path=log_path,
    )

    record = json.loads(log_path.read_text(encoding="utf-8"))
    assert set(record) == {
        "timestamp",
        "stage",
        "provider",
        "model",
        "params",
        "seed",
        "latency_seconds",
        "status",
        "error",
        "cost_note",
        "output_path",
    }
    assert record["timestamp"].endswith("Z")
    assert record["seed"] is None
    assert record["status"] == "ok"


def test_append_call_redacts_supplied_secret_from_error(tmp_path):
    log_path = tmp_path / "runs.jsonl"
    append_call(
        stage="smoke_text",
        provider="gemini",
        model="gemini-3.8-flash",
        params={"input": "tiny prompt"},
        seed=None,
        latency_seconds=0.25,
        status="error",
        error="request failed with sensitive-value",
        cost_note="unknown",
        output_path=None,
        secrets=("sensitive-value",),
        log_path=log_path,
    )

    line = log_path.read_text(encoding="utf-8")
    assert "sensitive-value" not in line
    assert "[REDACTED]" in line
