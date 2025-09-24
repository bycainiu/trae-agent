from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Callable, List, Optional
from .normalized_events import NormalizedEvent


class EventBus:
    """In-proc pub/sub with optional JSONL sink (append-only).
    Keep it simple and synchronous for TUI consumption.
    """

    def __init__(self) -> None:
        self._subscribers: List[Callable[[NormalizedEvent], None]] = []
        self._jsonl_path: Optional[Path] = None
        self._ensure_dir: Optional[Path] = None

    def set_jsonl_path(self, path: str | os.PathLike) -> None:
        p = Path(path)
        self._jsonl_path = p
        d = p.parent
        d.mkdir(parents=True, exist_ok=True)
        self._ensure_dir = d

    def subscribe(self, fn: Callable[[NormalizedEvent], None]) -> None:
        if fn not in self._subscribers:
            self._subscribers.append(fn)

    def publish(self, evt: NormalizedEvent) -> None:
        # fan out
        for fn in list(self._subscribers):
            try:
                fn(evt)
            except Exception:
                # best-effort: don't break others
                pass
        # jsonl sink
        if self._jsonl_path is not None:
            try:
                with self._jsonl_path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(evt.to_dict(), ensure_ascii=False) + "\n")
            except Exception:
                pass


_global_bus: Optional[EventBus] = None


def get_event_bus() -> EventBus:
    global _global_bus
    if _global_bus is None:
        _global_bus = EventBus()
    return _global_bus

