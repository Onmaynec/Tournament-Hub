from __future__ import annotations

import importlib

from tournament_hub.application.provider_gateway import (
    ClipDispatchRequest,
    ClipDispatchResult,
    ProviderAdapterRegistry,
    append_clip_window,
    deterministic_provider_job_id,
)
from tournament_hub.domain.enums import ClipExportStatus, VodProvider


class CustomClipAdapter:
    provider = VodProvider.CUSTOM
    name = "builtin.custom-query-window"

    async def dispatch_clip(self, request: ClipDispatchRequest) -> ClipDispatchResult:
        return ClipDispatchResult(
            status=ClipExportStatus.READY,
            adapter_name=self.name,
            clip_url=append_clip_window(
                request.vod_url,
                request.start_seconds,
                request.end_seconds,
            ),
        )


class WebhookClipAdapter:
    def __init__(self, provider: VodProvider) -> None:
        self.provider = provider
        self.name = f"builtin.{provider.value}-webhook"

    async def dispatch_clip(self, request: ClipDispatchRequest) -> ClipDispatchResult:
        return ClipDispatchResult(
            status=ClipExportStatus.PROCESSING,
            adapter_name=self.name,
            provider_job_id=deterministic_provider_job_id(self.provider, request.clip_id),
        )


def build_provider_adapter_registry(modules: str = "") -> ProviderAdapterRegistry:
    registry = ProviderAdapterRegistry()
    registry.register(CustomClipAdapter())
    for provider in (
        VodProvider.TWITCH,
        VodProvider.YOUTUBE,
        VodProvider.KICK,
        VodProvider.VK,
    ):
        registry.register(WebhookClipAdapter(provider))
    for module_name in (item.strip() for item in modules.split(",")):
        if not module_name:
            continue
        module = importlib.import_module(module_name)
        register_adapters = getattr(module, "register_adapters", None)
        if not callable(register_adapters):
            raise RuntimeError(
                f"Provider adapter module {module_name!r} must expose register_adapters(registry)"
            )
        register_adapters(registry)
    return registry
