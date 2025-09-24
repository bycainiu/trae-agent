from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional


_DEFAULT_ROLE_COLORS: Dict[str, str] = {
    "user": "\x1b[36m",      # cyan
    "planner": "\x1b[32m",   # green
    "coder": "\x1b[33m",     # yellow
    "reviewer": "\x1b[35m",  # magenta
    "system": "\x1b[34m",    # blue
}
RESET = "\x1b[0m"; BOLD = "\x1b[1m"; DIM = "\x1b[90m"


@dataclass
class Theme:
    role_colors: Dict[str, str] = field(default_factory=lambda: dict(_DEFAULT_ROLE_COLORS))
    layout: str = "chat"  # chat|graph|context

    def color_for(self, name: Optional[str]) -> str:
        n = (name or "").lower()
        return self.role_colors.get(n, self.role_colors.get("system", ""))

    def rich_style_for(self, name: Optional[str]) -> str:
        """Map ANSI color to a Rich style name for borders/titles.
        Fallback to 'white' when unknown.
        """
        ansi = self.color_for(name)
        mapping = {
            "\x1b[32m": "green",
            "\x1b[33m": "yellow",
            "\x1b[35m": "magenta",
            "\x1b[36m": "cyan",
            "\x1b[34m": "blue",
        }
        return mapping.get(ansi, "white")


def parse_ui_config_from_yaml(path: str) -> Optional[Theme]:
    try:
        import yaml  # type: ignore
    except Exception:
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        ui = data.get("ui") or {}
        theme = Theme()
        colors = ui.get("colors") or {}
        for k, v in colors.items():
            if isinstance(v, str) and v.startswith("\x1b"):
                theme.role_colors[k.lower()] = v
        # layout
        lay = ui.get("layout")
        if isinstance(lay, str) and lay in ("chat","graph","context"):
            theme.layout = lay
        return theme
    except Exception:
        return None

