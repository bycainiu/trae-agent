from __future__ import annotations

import asyncio
from typing import Any, List

from .bus import get_event_bus
from .normalized_events import make_event


class InstrumentedToolExecutor:
    """A thin wrapper around Trae's ToolExecutor/DockerToolExecutor.
    Publishes ToolCall events to the EventBus without modifying core code.
    """

    def __init__(self, original_executor: Any, *, agent_name: str | None = None) -> None:
        self._orig = original_executor
        self._agent = agent_name

    # ---- Passthrough helpers ----
    def __getattr__(self, name: str) -> Any:  # fallback for other attrs
        return getattr(self._orig, name)

    async def execute_tool_call(self, tool_call: Any) -> Any:
        bus = get_event_bus()
        # pre-event (arguments summarized best-effort)
        try:
            bus.publish(make_event(
                "ToolCall",
                agent=self._agent,
                team=None,
                phase="start",
                tool=getattr(tool_call, "name", None),
                call_id=getattr(tool_call, "call_id", None),
                id=getattr(tool_call, "id", None),
            ))
        except Exception:
            pass
        # call
        result = await self._orig.execute_tool_call(tool_call)
        # post-event
        try:
            bus.publish(make_event(
                "ToolCall",
                agent=self._agent,
                team=None,
                phase="end",
                tool=getattr(tool_call, "name", None),
                call_id=getattr(tool_call, "call_id", None),
                id=getattr(tool_call, "id", None),
                success=bool(getattr(result, "success", False)),
                error=getattr(result, "error", None),
            ))
        except Exception:
            pass
        return result

    async def sequential_tool_call(self, tool_calls: List[Any]) -> List[Any]:
        results: List[Any] = []
        for c in tool_calls:
            results.append(await self.execute_tool_call(c))
        return results

    async def parallel_tool_call(self, tool_calls: List[Any]) -> List[Any]:
        return await asyncio.gather(*[self.execute_tool_call(c) for c in tool_calls])

