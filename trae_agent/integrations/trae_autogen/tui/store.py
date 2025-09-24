from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..events.bus import get_event_bus
from ..events.normalized_events import NormalizedEvent


@dataclass
class _AgentInfo:
    name: str
    state: str = "Idle"
    msg_count: int = 0
    err_count: int = 0
    last_model: Optional[Dict[str, Any]] = None
    last_tool: Optional[Dict[str, Any]] = None


@dataclass
class StoreSnapshot:
    team: Optional[str]
    agents: List[str]
    agent_states: Dict[str, _AgentInfo]
    next_speakers: List[str]
    timeline: List[Dict[str, Any]]  # recent events


class Store:
    """In-memory store subscribed to EventBus; thread-safe for simple TUI render."""

    def __init__(self, max_timeline: int = 200) -> None:
        self._lock = threading.RLock()
        self._team: Optional[str] = None
        self._agents: Dict[str, _AgentInfo] = {}
        self._next_speakers: List[str] = []
        self._timeline: List[Dict[str, Any]] = []
        self._max_timeline = max_timeline

    def start(self) -> None:
        get_event_bus().subscribe(self._on_event)

    def reset(self) -> None:
        """Clear in-memory state for a new run/config without re-instantiating Store."""
        with self._lock:
            self._team = None
            self._agents.clear()
            self._next_speakers.clear()
            self._timeline.clear()

    # ---- Event handlers ----
    def _on_event(self, evt: NormalizedEvent) -> None:
        with self._lock:
            et = evt.type
            d = evt.data or {}
            ag = evt.agent or ""
            if et == "RunStart":
                self._team = evt.team or self._team
            elif et == "SpeakerSelect":
                self._next_speakers = list(d.get("next_speakers", []) or [])
            elif et == "Message":
                if ag:
                    ai = self._agents.setdefault(ag, _AgentInfo(name=ag))
                    ai.msg_count += 1
                self._append_timeline(evt, kind="Message", text=d.get("text", ""))
            elif et == "ModelCall":
                if ag:
                    ai = self._agents.setdefault(ag, _AgentInfo(name=ag))
                    ai.last_model = {
                        "step": d.get("step_number"),
                        "state": d.get("state"),
                        "has_content": d.get("has_content"),
                        "error": d.get("error"),
                    }
                    if ai.last_model.get("error"):
                        ai.err_count += 1
                self._append_timeline(evt, kind="ModelCall", text=d.get("state", ""), meta={
                    "step": d.get("step_number"),
                    "has_content": d.get("has_content"),
                    "error": d.get("error"),
                })
            elif et == "ToolCall":
                if ag:
                    ai = self._agents.setdefault(ag, _AgentInfo(name=ag))
                    ai.last_tool = {
                        "tool": d.get("tool"),
                        "ok": d.get("error") is None,
                    }
                    if d.get("error"):
                        ai.err_count += 1
                self._append_timeline(evt, kind="ToolCall", text=str(d.get("tool")), meta={
                    "tool": d.get("tool"),
                    "phase": d.get("phase"),
                    "ok": (d.get("error") is None) if (d.get("phase") == "end") else None,
                })
            elif et == "StateChange":
                if ag:
                    ai = self._agents.setdefault(ag, _AgentInfo(name=ag))
                    ai.state = d.get("state", ai.state)
                    if not d.get("success", True):
                        ai.err_count += 1
                self._append_timeline(evt, kind="StateChange", text=d.get("state", ""))
            elif et == "ContextUpdate":
                self._append_timeline(evt, kind="ContextUpdate", text=str(d.get("summary", "")), meta={
                    "op": d.get("op"), "name": d.get("name"), "size": d.get("size")
                })
            elif et == "TaskResult":
                self._append_timeline(evt, kind="TaskResult", text=str(d.get("stop_reason", "")))

    def _append_timeline(self, evt: NormalizedEvent, *, kind: str, text: str, meta: dict | None = None) -> None:
        self._timeline.append({
            "ts": evt.ts,
            "type": kind,
            "agent": evt.agent,
            "team": evt.team,
            "text": text,
            "meta": meta or {},
        })
        if len(self._timeline) > self._max_timeline:
            # keep last N
            self._timeline[:] = self._timeline[-self._max_timeline:]

    # ---- Selectors ----
    def snapshot(self, last: int = 30) -> StoreSnapshot:
        with self._lock:
            agents_sorted = sorted(self._agents.keys())
            recent = self._timeline[-last:]
            return StoreSnapshot(
                team=self._team,
                agents=agents_sorted,
                agent_states={k: self._agents[k] for k in agents_sorted},
                next_speakers=list(self._next_speakers),
                timeline=list(recent),
            )

