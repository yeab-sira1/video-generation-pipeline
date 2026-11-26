import pytest

from heritage_pipeline.core.retry import retry_with_backoff


def test_retry_eventual_success():
    calls = []
    def operation(attempt):
        calls.append(attempt)
        if attempt < 3:
            raise RuntimeError("retry")
        return "ok"
    assert retry_with_backoff(operation, attempts=3, delay_s=0) == "ok"
    assert calls == [1, 2, 3]


def test_retry_raises_last_error():
    def operation(attempt):
        raise RuntimeError("failure")
    with pytest.raises(RuntimeError, match="failure"):
        retry_with_backoff(operation, attempts=2, delay_s=0)
