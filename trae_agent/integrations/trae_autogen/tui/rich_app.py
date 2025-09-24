from __future__ import annotations

import asyncio
from typing import Callable, Awaitable, Optional, List
import time

from textual.app import App, ComposeResult
from textual.widgets import Header, Footer, Input, RichLog, Static
from textual.containers import Horizontal, Vertical
from rich.text import Text
from rich.panel import Panel
from rich.rule import Rule
from rich.spinner import Spinner
from rich import box

from .store import Store, StoreSnapshot
from .config import Theme, RESET
from .views.graph_view import render_graph, render_graph_rich


class IntegraTUI(App):
    CSS_PATH = "integra.css"

    def __init__(self, store: Store, ui_theme: Theme, on_user_input: Callable[[str], Awaitable[None]], *, title: str = "TraeIntegra", get_config_info: Optional[Callable[[], str]] = None) -> None:
        super().__init__()
        self.store = store
        self.ui_theme = ui_theme
        self.on_user_input = on_user_input
        self.title = title
        self._last_seen_ts: float = 0.0
        self._last_seen_evt_ts: float = 0.0
        self.chat_log: RichLog | None = None
        self.events_log: RichLog | None = None
        self.graph_view: Static | None = None
        self.input_box: Input | None = None
        self.show_details: bool = False
        self.use_rich_graph: bool = True
        self.border_mode: int = 0  # 0=rounded,1=heavy,2=square
        self.show_mode: str = "chat"  # chat|graph|context
        self.get_config_info = get_config_info

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal():
            self.chat_log = RichLog(id="chat_log", wrap=True, markup=False)
            yield self.chat_log
            with Vertical():
                self.graph_view = Static("(graph)", id="graph_panel")
                yield self.graph_view
                self.events_log = RichLog(id="events_log", wrap=True, markup=False)
                yield self.events_log
        # status bar for live spinner
        self.status_bar = Static(id="status_bar")
        yield self.status_bar
        self.input_box = Input(placeholder="输入消息并回车发送…… (/help 查看命令)", id="user_input")
        yield self.input_box
        yield Footer()

    async def on_mount(self) -> None:
        self.store.start()
        self.set_interval(0.3, self._tick_update)
        if self.input_box:
            self.input_box.focus()

    async def _tick_update(self) -> None:
        snap = self.store.snapshot(last=200)
        self._update_chat(snap)
        self._update_events(snap)
        self._update_graph(snap)
        self._update_status(snap)

    def _update_graph(self, snap: StoreSnapshot) -> None:
        if not self.graph_view:
            return
        if getattr(self, "use_rich_graph", True):
            self.graph_view.update(render_graph_rich(snap, self.ui_theme))
        else:
            text = render_graph(snap, self.ui_theme)
            self.graph_view.update(Text.from_ansi(text))

    def _update_chat(self, snap: StoreSnapshot) -> None:
        if not self.chat_log:
            return
        border_box = [box.ROUNDED, box.HEAVY, box.SQUARE][self.border_mode % 3]

        if self.show_mode != "chat":
            return
        for ev in snap.timeline:
            ts = float(ev.get("ts", 0.0))
            if ts <= self._last_seen_ts:
                continue
            a = ev.get("agent") or "system"
            color = self.ui_theme.color_for(a)
            typ = ev.get("type")
            text = (ev.get("text") or "").strip()
            # render as panel with speaker label
            # Title with badges
            badge = {
                "ToolCall": "⚒️",
                "ModelCall": "🤖",
                "StateChange": "⏱",
                "Message": "💬",
                "ContextUpdate": "🧠",
                "TaskResult": "✅",
            }.get(str(typ or ""), "💬")
            title = Text.from_ansi(f"{color}{badge} {a}{RESET}")
            border_style = self.ui_theme.rich_style_for(a)
            if typ == "ToolCall":
                meta = ev.get("meta") or {}
                tool = meta.get("tool") or "?"
                phase = meta.get("phase") or "?"
                ok = meta.get("ok")
                status = "等待" if ok is None else ("成功" if ok else "失败")
                subtitle = time.strftime("%H:%M:%S", time.localtime(ts))
                body = Text.from_ansi(f"{color}工具调用{RESET}\n• 工具: {tool}\n• 阶段: {phase}\n• 状态: {status}")
                card = Panel(body, title=title, subtitle=subtitle, border_style=border_style, box=border_box)
            elif typ == "ModelCall":
                meta = ev.get("meta") or {}
                step = meta.get("step")
                err = meta.get("error")
                state = text or ""
                summary = f"step={step} state={state}"
                if err:
                    summary += f"\nerror={err}"
                subtitle = time.strftime("%H:%M:%S", time.localtime(ts))
                body = Text.from_ansi(f"{color}模型调用{RESET}\n{summary}")
                card = Panel(body, title=title, subtitle=subtitle, border_style=border_style, box=border_box)
            elif typ == "StateChange":
                subtitle = time.strftime("%H:%M:%S", time.localtime(ts))
                body = Text.from_ansi(f"{color}状态变更{RESET}\n{text}")
                card = Panel(body, title=title, subtitle=subtitle, border_style=border_style, box=border_box)
            else:
                # Message / ContextUpdate / TaskResult
                label = "消息" if typ == "Message" else ("上下文" if typ == "ContextUpdate" else typ)
                # 详情折叠：仅在 show_details==True 时展示全文
                content = text if getattr(self, "show_details", False) else (text[:240] + ("…" if len(text) > 240 else ""))
                subtitle = time.strftime("%H:%M:%S", time.localtime(ts))
                body = Text.from_ansi(f"{color}{label}{RESET}\n{content}")
                card = Panel(body, title=title, subtitle=subtitle, border_style=border_style, box=border_box)
            self.chat_log.write(Rule(style="grey50"))
            self.chat_log.write(card)
            self._last_seen_ts = ts

    def _update_events(self, snap: StoreSnapshot) -> None:
        if self.show_mode != "context" or not self.events_log:
            return
        interesting = {"ModelCall", "StateChange", "ToolCall"}
        for ev in snap.timeline:
            ts = float(ev.get("ts", 0.0))
            if ts <= self._last_seen_evt_ts:
                continue
            if ev.get("type") not in interesting:
                continue
            a = ev.get("agent") or "system"
            color = self.ui_theme.color_for(a)
            typ = ev.get("type")
            meta = ev.get("meta") or {}
            txt = ev.get("text") or ""
            if typ == "ModelCall":
                step = meta.get("step")
                err = meta.get("error")
                tail = f"step={step} state={txt}"
                if err:
                    tail += f" | error={err}"
                body = Text.from_ansi(f"{color}Model{RESET} {a} {tail}")
            elif typ == "ToolCall":
                tool = meta.get("tool") or "?"
                phase = meta.get("phase") or "?"
                ok = meta.get("ok")
                stat = "等待" if ok is None else ("成功" if ok else "失败")
                body = Text.from_ansi(f"{color}Tool{RESET} {a} {tool} {phase} {stat}")
            else:  # StateChange
                body = Text.from_ansi(f"{color}State{RESET} {a} {txt}")
            self.events_log.write(body)
            self._last_seen_evt_ts = ts

    async def on_input_submitted(self, event: Input.Submitted) -> None:  # type: ignore[override]
        content = (event.value or "").strip()
        if not content:
            return
        if self.input_box:
            self.input_box.value = ""
        # Simple slash commands
        if content in ("/help", "help"):
            if self.chat_log:
                self.chat_log.write(Text.from_ansi("\x1b[33m命令: /help /clear /quit /team\x1b[0m"))
            return
        if content in ("/team", "team"):
            snap = self.store.snapshot()
            agents = ", ".join(snap.agents) if snap.agents else "(none)"
            nexts = ", ".join(snap.next_speakers) if snap.next_speakers else "(none)"
            team_name = snap.team or "<team>"
            msg = f"\x1b[36mTeam: {team_name}\x1b[0m\nAgents: {agents}\nNext: {nexts}"
            if self.chat_log:
                self.chat_log.write(Text.from_ansi(msg))
            return
        if content.startswith("/view "):
            mode = content.split(" ",1)[1].strip()
            if mode in ("chat","graph","context"):
                self.show_mode = mode
                # 清屏以便重新渲染
                if self.chat_log: self.chat_log.clear()
                if self.events_log: self.events_log.clear()
                self._last_seen_ts = 0.0; self._last_seen_evt_ts = 0.0
                if self.chat_log:
                    self.chat_log.write(Text.from_ansi(f"\x1b[33m已切换视图：{mode}\x1b[0m"))
            else:
                if self.chat_log:
                    self.chat_log.write(Text.from_ansi("\x1b[31m用法：/view chat|graph|context\x1b[0m"))
            return
        if content in ("/config", "config"):
            info = self.get_config_info() if callable(self.get_config_info) else None
            if not info:
                info = "当前未提供配置摘要。可通过 /load <yaml> 重新加载配置。"
            if self.chat_log:
                self.chat_log.write(Text.from_ansi(info))
            return
        if content in ("/clear", "clear"):
            if self.chat_log:
                self.chat_log.clear()
                self._last_seen_ts = 0.0
            if self.events_log:
                self.events_log.clear()
                self._last_seen_evt_ts = 0.0
            return
        if content in ("/quit", "quit", ":q"):
            await self.action_quit()
            return
        await self.on_user_input(content)

    async def on_key(self, event) -> None:  # type: ignore[override]
        key = getattr(event, "key", "")
        k = key.lower()
        if k == "d":
            # Toggle detail mode and reset logs to re-render
            self.show_details = not self.show_details
            if self.chat_log:
                self.chat_log.clear()
            if self.events_log:
                self.events_log.clear()
            self._last_seen_ts = 0.0
            self._last_seen_evt_ts = 0.0
        elif k == "b":
            # Cycle border style
            self.border_mode = (self.border_mode + 1) % 3
            if self.chat_log:
                self.chat_log.clear()
                self._last_seen_ts = 0.0
        elif k == "g":
            # Toggle rich graph rendering
            self.use_rich_graph = not self.use_rich_graph
            # Force immediate refresh
            self._update_graph(self.store.snapshot(last=200))

    def _update_status(self, snap: StoreSnapshot) -> None:
        if not hasattr(self, "status_bar") or self.status_bar is None:
            return
        running = []
        for name, info in snap.agent_states.items():
            if getattr(info, "state", "") in {"Running", "Busy"}:
                running.append(name)
        if running:
            spinners = "  ".join([f"{self.ui_theme.color_for(n)}{n}{RESET}" for n in running])
            self.status_bar.update(Panel(Spinner("dots", text=f"正在等待模型响应：{spinners}"), box=box.SIMPLE))
        else:
            self.status_bar.update(Panel(Text.from_ansi("\x1b[90m空闲\x1b[0m"), box=box.SIMPLE))

