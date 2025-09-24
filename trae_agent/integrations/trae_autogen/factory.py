from __future__ import annotations

import json
from pathlib import Path
from typing import List, Tuple, Optional

# yaml is optional; imported lazily in loader to avoid hard dependency
from autogen_agentchat.conditions import MaxMessageTermination, TextMentionTermination
from autogen_agentchat.base import ChatAgent, TerminationCondition, Team
from autogen_agentchat.teams import RoundRobinGroupChat, SelectorGroupChat

from .config import MultiAgentConfig
from .trae_chat_agent import TraeChatAgent


def _choose_termination(cfg_term) -> Optional[TerminationCondition]:
    # Prefer text mention if provided; fallback to max_messages; otherwise None
    if cfg_term and cfg_term.text_mention:
        return TextMentionTermination(cfg_term.text_mention)
    if cfg_term and cfg_term.max_messages:
        return MaxMessageTermination(max_messages=cfg_term.max_messages)
    return None


def load_multi_agent_config(path: str | Path) -> MultiAgentConfig:
    p = Path(path)
    content = p.read_text(encoding="utf-8")
    if p.suffix.lower() in {".yaml", ".yml"}:
        try:
            import yaml  # type: ignore
        except Exception as e:
            raise ImportError("PyYAML is required to load YAML configs. Install pyyaml or use JSON.") from e
        data = yaml.safe_load(content)
    elif p.suffix.lower() == ".json":
        data = json.loads(content)
    else:
        # Try YAML first, fallback to JSON
        try:
            import yaml  # type: ignore
            data = yaml.safe_load(content)
        except Exception:
            data = json.loads(content)
    return MultiAgentConfig.model_validate(data)


def build_agents_and_team(cfg: MultiAgentConfig) -> Tuple[Team, List[TraeChatAgent]]:
    # 1) Build agents from their component configs
    agents_obj = [TraeChatAgent._from_config(a) for a in cfg.agents]
    participants: List[ChatAgent | Team] = list(agents_obj)

    # 2) Build termination
    termination: Optional[TerminationCondition] = _choose_termination(cfg.team.termination)

    # 3) Assemble team
    team_type = (cfg.team.type or "round_robin").lower()
    if team_type == "round_robin":
        team = RoundRobinGroupChat(
            participants,
            name=cfg.team.name,
            description=cfg.team.description,
            termination_condition=termination,
            max_turns=cfg.team.max_turns,
            emit_team_events=cfg.team.emit_team_events,
        )
        return team, agents_obj

    if team_type == "selector":
        # Require a model_client; we try to create an OpenAI client if provider/model are supplied
        model_client = None
        sel = cfg.team.selector
        if sel and sel.provider == "openai":
            try:
                from autogen_ext.models.openai import OpenAIChatCompletionClient  # type: ignore

                model_name = sel.model or "gpt-4o-mini"
                model_client = OpenAIChatCompletionClient(model=model_name)
            except Exception as e:  # pragma: no cover - optional dependency
                raise RuntimeError(
                    "SelectorGroupChat requires a ChatCompletionClient. autogen_ext OpenAI client not available."
                ) from e
        if model_client is None:
            raise ValueError(
                "Selector team requires selector.model and selector.provider, or inject a model_client externally."
            )
        allow_repeat = bool(sel.allow_repeated_speaker if sel is not None else True)
        if sel and sel.prompt:
            team = SelectorGroupChat(
                participants,
                model_client=model_client,
                name=cfg.team.name,
                description=cfg.team.description,
                termination_condition=termination,
                max_turns=cfg.team.max_turns,
                allow_repeated_speaker=allow_repeat,
                emit_team_events=cfg.team.emit_team_events,
                selector_prompt=sel.prompt,
            )
        else:
            team = SelectorGroupChat(
                participants,
                model_client=model_client,
                name=cfg.team.name,
                description=cfg.team.description,
                termination_condition=termination,
                max_turns=cfg.team.max_turns,
                allow_repeated_speaker=allow_repeat,
                emit_team_events=cfg.team.emit_team_events,
            )
        return team, agents_obj

    raise ValueError(f"Unsupported team type: {cfg.team.type}")

