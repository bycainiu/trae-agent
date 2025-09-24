from __future__ import annotations

import json
import time
from dataclasses import dataclass, asdict
from typing import Any, Dict, Optional


@dataclass
class NormalizedEvent:
    """A minimal, transport-agnostic event model for TUI/archival.
    type: logical event kind (Message|ModelCall|ToolCall|SpeakerSelect|StateChange|ContextUpdate|TaskResult)
    team: team name/id if available
    agent: speaker/owner agent name if applicable
    ts: unix seconds
    data: free-form small dict (keep redacted)
    """

    type: str
    team: Optional[str]
    agent: Optional[str]
    ts: float
    data: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        # Ensure data is JSON-safe best-effort
        try:
            json.dumps(d)
        except Exception:
            d["data"] = {k: str(v) for k, v in (self.data or {}).items()}
        return d


def now_ts() -> float:
    return time.time()


def make_event(event_type: str, *, team: Optional[str] = None, agent: Optional[str] = None, **data: Any) -> NormalizedEvent:
    return NormalizedEvent(type=event_type, team=team, agent=agent, ts=now_ts(), data=data)

