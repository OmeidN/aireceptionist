"""Provider selection. Real adapters register themselves here in later milestones."""

from core.providers.registry import ProviderRegistry, UnknownProviderError

__all__ = ["ProviderRegistry", "UnknownProviderError"]
