from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence

from .live_channels import CommandRunner, RUNNER_ERRORS, Runner


class SkuLookup:
    def __init__(
        self,
        runner: Optional[Runner] = None,
        commands: Optional[Mapping[str, Sequence[str]]] = None,
    ) -> None:
        self.runner = runner if runner is not None else CommandRunner(commands)

    def equivalent(self, platform: str, sku: str) -> str | None:
        if not isinstance(platform, str) or not platform.strip():
            return None
        if not isinstance(sku, str) or not sku.strip():
            return None
        request = {
            "operation": "equivalent",
            "read_only": True,
            "platform": platform.strip(),
            "sku": sku.strip(),
        }
        try:
            payload: Any = self.runner(request)
        except RUNNER_ERRORS:
            return None
        if not isinstance(payload, Mapping):
            return None
        if payload.get("ok") is not True or payload.get("confirmed") is not True:
            return None
        equivalent = payload.get("equivalent")
        if not isinstance(equivalent, str) or not equivalent.strip():
            return None
        return equivalent.strip()
