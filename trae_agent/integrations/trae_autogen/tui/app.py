from __future__ import annotations

import asyncio
import os
from typing import Optional

from .store import Store
from .config import Theme
from .views.chat_view import render_chat
from .views.graph_view import render_graph
from .views.context_view import render_context


CLEAR = "\x1b[2J\x1b[H"


class SimpleTUI:
    """A minimal, dependency-free TUI that renders Store snapshots periodically.
    This is a stopgap before adopting a richer TUI framework. It subscribes to the
    global EventBus via Store.start() and periodically re-renders the screen.
    """

    def __init__(self, store: Store, *, interval_sec: float = 0.5, show: str = "chat", theme: Theme | None = None) -> None:
        self.store = store
        self.interval = interval_sec
        self.view = show  # chat|graph|context
        self.theme = theme or Theme()
        self._running = False

    async def run(self) -> None:
        self._running = True
        self.store.start()
        try:
            while self._running:
                snap = self.store.snapshot()
                os.sys.stdout.write(CLEAR)
                os.sys.stdout.flush()
                header = "Trae×AutoGen TUI (view=%s)  -  press Ctrl+C to exit" % self.view
                print(header)
                print("-")
                if self.view == "graph":
                    print(render_graph(snap, self.theme))
                    print()
                    print(render_chat(snap, self.theme))
                elif self.view == "context":
                    print(render_context(snap, self.theme))
                    print()
                    print(render_chat(snap, self.theme))
                else:
                    print(render_chat(snap, self.theme))
                    print()
                    print(render_graph(snap, self.theme))
                await asyncio.sleep(self.interval)
        except asyncio.CancelledError:
            pass
        finally:
            self._running = False

    def stop(self) -> None:
        self._running = False

