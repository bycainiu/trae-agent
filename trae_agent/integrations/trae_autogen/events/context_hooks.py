from __future__ import annotations

from typing import Any

from .bus import get_event_bus
from .normalized_events import make_event


_installed = False


def install_memory_hooks() -> None:
    """Best-effort runtime monkeypatch for AutoGen ListMemory to emit ContextUpdate events.
    Does nothing if autogen_core.memory._list_memory is not importable.
    """
    global _installed
    if _installed:
        return
    try:
        from autogen_core.memory._list_memory import ListMemory  # type: ignore
    except Exception:
        return

    bus = get_event_bus()

    # Patch add()
    if not hasattr(ListMemory, "__orig_add__"):
        ListMemory.__orig_add__ = ListMemory.add  # type: ignore[attr-defined]

        async def _patched_add(self, content: Any):  # type: ignore[no-redef]
            res = await ListMemory.__orig_add__(self, content)  # type: ignore[attr-defined]
            try:
                bus.publish(make_event(
                    "ContextUpdate", agent=None, team=None,
                    op="add", name=getattr(self, "name", None), size=len(getattr(self, "content", []) or []),
                    summary=str(getattr(content, "content", ""))[:120]
                ))
            except Exception:
                pass
            return res

        ListMemory.add = _patched_add  # type: ignore[assignment]

    # Patch update_context()
    if not hasattr(ListMemory, "__orig_update_ctx__") and hasattr(ListMemory, "update_context"):
        ListMemory.__orig_update_ctx__ = ListMemory.update_context  # type: ignore[attr-defined]

        async def _patched_update_context(self, model_context: Any):  # type: ignore[no-redef]
            res = await ListMemory.__orig_update_ctx__(self, model_context)  # type: ignore[attr-defined]
            try:
                bus.publish(make_event(
                    "ContextUpdate", agent=None, team=None,
                    op="update_context", name=getattr(self, "name", None), size=len(getattr(self, "content", []) or [])
                ))
            except Exception:
                pass
            return res

        ListMemory.update_context = _patched_update_context  # type: ignore[assignment]

    _installed = True

