from __future__ import annotations

from typing import List
from ..store import StoreSnapshot, _AgentInfo
from ..config import Theme, RESET, BOLD, DIM


def render_chat(snapshot: StoreSnapshot, theme: Theme) -> str:
    lines: List[str] = []
    team = snapshot.team or "<team>"
    lines.append(f"{DIM}=== CHAT TIMELINE (team={team}) ==={RESET}")
    for ev in snapshot.timeline:
        a = ev.get("agent") or "system"
        color = theme.color_for(a)
        t = (ev.get("text") or "").strip()
        t = t[:240] + ("..." if len(t) > 240 else "")
        typ = ev.get("type")
        if typ == "ToolCall":
            meta = ev.get("meta") or {}
            tool = meta.get("tool") or "?"
            phase = meta.get("phase") or "?"
            ok = meta.get("ok")
            status = "" if ok is None else (" ok" if ok else " fail")
            lines.append(f"{color}[ToolCall]{RESET} {a} tool={tool} phase={phase}{status}")
        else:
            lines.append(f"{color}[{typ}] {a}{RESET} {t}")
    return "\n".join(lines)

