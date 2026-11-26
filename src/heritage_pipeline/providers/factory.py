from .base import Provider, ProviderNotConfigured
from .mock import MockProvider


def get_provider(name: str) -> Provider:
    if name.lower() == "mock":
        return MockProvider()
    raise ProviderNotConfigured(
        f"Provider '{name}' is not configured. No real provider integration is included; "
        "use IMAGE_PROVIDER=mock, VIDEO_PROVIDER=mock, MUSIC_PROVIDER=mock, "
        "and NARRATION_PROVIDER=mock."
    )
