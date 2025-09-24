from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field

from .trae_chat_agent import TraeChatAgentComponentConfig


class TerminationConfig(BaseModel):
    text_mention: Optional[str] = Field(default="TERMINATE", description="Terminate when text is mentioned")
    max_messages: Optional[int] = Field(default=20, description="Terminate after N messages")


class SelectorConfig(BaseModel):
    allow_repeated_speaker: bool = True
    prompt: Optional[str] = None
    # Optional: model settings for selector; if omitted, caller must supply a model_client
    model: Optional[str] = None  # e.g., "gpt-4o-mini"
    provider: Optional[str] = None  # e.g., "openai"


class TeamConfig(BaseModel):
    type: str = Field(default="round_robin", description="round_robin | selector")
    name: Optional[str] = None
    description: Optional[str] = None
    max_turns: Optional[int] = None
    emit_team_events: bool = False
    termination: TerminationConfig = Field(default_factory=TerminationConfig)
    selector: Optional[SelectorConfig] = None


class MultiAgentConfig(BaseModel):
    agents: List[TraeChatAgentComponentConfig]
    team: TeamConfig = Field(default_factory=TeamConfig)

