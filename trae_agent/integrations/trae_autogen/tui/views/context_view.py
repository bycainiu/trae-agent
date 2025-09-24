from __future__ import annotations

from typing import List
from ..store import StoreSnapshot
from ..config import Theme, RESET, DIM


def render_context(snapshot: StoreSnapshot, theme: Theme, limit: int = 20) -> str:
    lines: List[str] = []
    team = snapshot.team or "<team>"
    lines.append(f"{DIM}=== CONTEXT UPDATES (team={team}) ==={RESET}")
    ctx = [ev for ev in snapshot.timeline if ev.get("type") == "ContextUpdate"]
    if not ctx:
        lines.append("(no context updates)")
        return "\n".join(lines)
    for ev in ctx[-limit:]:
        a = ev.get("agent") or "system"
        color = theme.color_for(a)
        meta = ev.get("meta") or {}
        op = meta.get("op") or "?"
        name = meta.get("name") or ""
        size = meta.get("size")
        text = (ev.get("text") or "").strip()
        suffix = f" size={size}" if size is not None else ""
        nm = f" name={name}" if name else ""
        lines.append(f"{color}[Context]{RESET} {a} op={op}{nm}{suffix} {text}")
    return "\n".join(lines)

