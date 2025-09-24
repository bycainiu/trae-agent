from __future__ import annotations

from pathlib import Path
from typing import List

from .store import StoreSnapshot
from .config import Theme, RESET


def render_transcript(snapshot: StoreSnapshot, theme: Theme) -> str:
    lines: List[str] = []
    team = snapshot.team or "<team>"
    lines.append(f"# Transcript (team={team})\n")
    for ev in snapshot.timeline:
        a = ev.get("agent") or "system"
        typ = ev.get("type") or "Event"
        meta = ev.get("meta") or {}
        text = (ev.get("text") or "").strip()
        if typ == "ToolCall":
            tool = meta.get("tool") or "?"
            phase = meta.get("phase") or "?"
            ok = meta.get("ok")
            if ok is True:
                status = "ok"
            elif ok is False:
                status = "fail"
            else:
                status = "?"
            lines.append(f"- [{typ}] {a} tool={tool} phase={phase} status={status}")
        else:
            # normal message line
            if text:
                lines.append(f"- [{typ}] {a}: {text}")
            else:
                lines.append(f"- [{typ}] {a}")
    lines.append("")
    return "\n".join(lines)


def write_transcript_md(path: str | Path, snapshot: StoreSnapshot, theme: Theme) -> None:
    Path(path).write_text(render_transcript(snapshot, theme), encoding="utf-8")

