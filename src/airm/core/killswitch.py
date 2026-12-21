from __future__ import annotations

from airm.core.config import Settings


def is_ai_disabled(settings: Settings, tenant_kill_switch: bool = False) -> bool:
    return settings.ai_kill_switch or tenant_kill_switch
