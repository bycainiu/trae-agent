"""
Backward-compat shim for legacy name `TraeCoderAgent`.
Prefer importing `TraeChatAgent` going forward.
"""
from __future__ import annotations

from .trae_chat_agent import (
    TraeChatAgent as TraeCoderAgent,
    TraeChatAgentComponentConfig as TraeCoderAgentComponentConfig,
)

