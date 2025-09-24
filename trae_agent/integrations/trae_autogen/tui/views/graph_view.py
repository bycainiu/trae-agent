from __future__ import annotations

from typing import List, Tuple
from rich.table import Table
from rich.panel import Panel
from rich.text import Text

from ..store import StoreSnapshot
from ..config import Theme, RESET, DIM

ARROW = "[90m[0m[37m[0m[90m[0m[37m[0m\u2500\u25B6"

# normalize arrow to plain unicode to avoid style parsing issues
ARROW = "\u2500\u25B6"


def _last_message_edges(snapshot: StoreSnapshot, limit: int = 6) -> List[Tuple[str, str]]:
    pairs: List[Tuple[str, str]] = []
    prev: str | None = None
    for ev in snapshot.timeline:
        if ev.get("type") != "Message":
            continue
        ag = ev.get("agent")
        if not ag:
            continue
        if prev and prev != ag:
            pairs.append((prev, ag))
        prev = ag
    return pairs[-limit:]


def render_graph(snapshot: StoreSnapshot, theme: Theme) -> str:
    lines: List[str] = []
    team = snapshot.team or "<team>"
    lines.append(f"{DIM}=== TEAM GRAPH (team={team}) ==={RESET}")

    if not snapshot.agents:
        lines.append("(no agents yet)")
        return "\n".join(lines)

    # Node row
    node_parts: List[str] = []
    for name in snapshot.agents:
        st = snapshot.agent_states.get(name)
        marker = "●" if (st and st.state not in ("Error", "Idle")) else ("×" if st and st.state == "Error" else "○")
        color = theme.color_for(name)
        node_parts.append(f" {marker} {color}{name}{RESET} ")
    lines.append(" ─┬─ ".join(node_parts))

    # Edges from recent message flow
    edges = _last_message_edges(snapshot, limit=8)
    if edges:
        lines.append("")
        for a, b in edges:
            ca = theme.color_for(a)
            cb = theme.color_for(b)
            lines.append(f"  {ca}{a}{RESET} ─▶ {cb}{b}{RESET}")

    # Next speakers hint
    if snapshot.next_speakers:
        lines.append("")
        lines.append("  Next: " + ", ".join(snapshot.next_speakers))
    return "\n".join(lines)


def render_graph_rich(snapshot: StoreSnapshot, theme: Theme) -> Panel:
    """Rich renderable graph: colored node table + recent message flow."""
    team = snapshot.team or "<team>"
    table = Table.grid(expand=True)
    table.add_column("Agent", style="bold")
    table.add_column("State")
    table.add_column("Msgs", justify="right")
    table.add_column("Errs", justify="right")

    if not snapshot.agents:
        table.add_row("(none)", "-", "0", "0")
    else:
        for name in snapshot.agents:
            st = snapshot.agent_states.get(name)
            marker = "●" if (st and st.state not in ("Error", "Idle")) else ("×" if st and st.state == "Error" else "○")
            style = theme.rich_style_for(name)
            table.add_row(Text(f"{marker} {name}", style=style),
                          Text(str(st.state if st else "Idle"), style=style),
                          str(st.msg_count if st else 0),
                          str(st.err_count if st else 0))

    edges = _last_message_edges(snapshot, limit=8)
    if edges:
        table.add_row("", "", "", "")
        for a, b in edges:
            sa = theme.rich_style_for(a)
            sb = theme.rich_style_for(b)
            table.add_row(Text(a, style=sa), Text("→"), Text(b, style=sb), "")

    title = Text(f"TEAM GRAPH (team={team})", style="bold white")
    return Panel(table, title=title, border_style="cyan", expand=True)
