import pytest

from heritage_pipeline.providers.base import ProviderNotConfigured
from heritage_pipeline.providers.factory import get_provider
from heritage_pipeline.providers.mock import MockProvider


def test_mock_provider_interface(tmp_path):
    provider = get_provider("mock")
    assert isinstance(provider, MockProvider)
    target = tmp_path / "asset.txt"
    result = provider.generate({"prompt": "test"}, target)
    assert result == target
    assert target.exists()


def test_real_provider_requires_configuration():
    with pytest.raises(ProviderNotConfigured):
        get_provider("some-real-provider")
