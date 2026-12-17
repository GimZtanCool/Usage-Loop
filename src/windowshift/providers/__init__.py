"""Provider registry for windowshift."""

from __future__ import annotations

from windowshift.config import AppConfig
from windowshift.providers.agy import AgyProvider
from windowshift.providers.base import DoctorReport, PingResult, ProviderAdapter
from windowshift.providers.codex import CodexProvider

PROVIDER_NAMES: tuple[str, ...] = ("agy", "codex")


def get_all_providers(config: AppConfig) -> list[ProviderAdapter]:
    return [AgyProvider(config.agy), CodexProvider(config.codex)]


def get_enabled_providers(config: AppConfig) -> list[ProviderAdapter]:
    return [p for p in get_all_providers(config) if p.enabled]


def get_provider(config: AppConfig, name: str) -> ProviderAdapter:
    normalized = name.strip().lower()
    if normalized == "agy":
        return AgyProvider(config.agy)
    if normalized == "codex":
        return CodexProvider(config.codex)
    raise KeyError(f"Unknown provider {name!r}. Supported providers: {', '.join(PROVIDER_NAMES)}")


__all__ = [
    "AgyProvider",
    "CodexProvider",
    "DoctorReport",
    "PROVIDER_NAMES",
    "PingResult",
    "ProviderAdapter",
    "get_all_providers",
    "get_enabled_providers",
    "get_provider",
]
