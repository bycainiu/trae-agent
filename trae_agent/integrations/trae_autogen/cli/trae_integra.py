from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from pathlib import Path
from typing import AsyncGenerator

# Ensure vendored AutoGen on sys.path if VENDORED_AUTOGEN is set
if os.environ.get("VENDORED_AUTOGEN", "").strip():
    here = Path(__file__).resolve()
    for base in [here.parent, *here.parents]:
        pkgs = base / ".." / ".." / ".." / "third_party" / "autogen" / "python" / "packages"
        pkgs = pkgs.resolve()
        if pkgs.exists():
            for child in pkgs.iterdir():
                src = child / "src"
                if src.exists():
                    p = str(src)
                    if p not in sys.path:
                        sys.path.insert(0, p)
            break

# Work around missing dist-info when using vendored AutoGen from source
try:
    import importlib.metadata as _im  # type: ignore
    _orig_version = _im.version  # type: ignore[attr-defined]
    def _safe_version(name: str) -> str:
        try:
            return _orig_version(name)
        except Exception:
            if name.startswith("autogen_") or name.startswith("autogen-"):
                return "0.0.0"
            raise
    _im.version = _safe_version  # type: ignore[assignment]
except Exception:
    pass

from autogen_agentchat.base import Response, TaskResult
from autogen_agentchat.messages import BaseAgentEvent, BaseChatMessage, ModelClientStreamingChunkEvent

from trae_agent.integrations.trae_autogen.factory import load_multi_agent_config, build_agents_and_team
from trae_agent.integrations.trae_autogen.events.bus import get_event_bus
from trae_agent.integrations.trae_autogen.events.normalized_events import make_event
from trae_agent.integrations.trae_autogen.events.context_hooks import install_memory_hooks
from trae_agent.integrations.trae_autogen.tui.store import Store
from trae_agent.integrations.trae_autogen.tui.config import Theme, parse_ui_config_from_yaml
from trae_agent.integrations.trae_autogen.tui.rich_app import IntegraTUI


async def drain_team_stream(team, task: str) -> None:
    """Run a single turn for `task`, normalize events to EventBus."""
    bus = get_event_bus()
    async for event in team.run_stream(task=task):
        if isinstance(event, Response):
            cm = event.chat_message
            bus.publish(make_event("Message", agent=str(cm.source) if cm.source else None, team=getattr(team, "name", None), text=cm.to_text()))
        elif isinstance(event, TaskResult):
            bus.publish(make_event("TaskResult", team=getattr(team, "name", None), agent=None, stop_reason=str(event.stop_reason), message_count=len(event.messages)))
            break
        elif isinstance(event, BaseChatMessage):
            if isinstance(event, ModelClientStreamingChunkEvent):
                pass
            else:
                bus.publish(make_event("Message", agent=str(event.source) if event.source else None, team=getattr(team, "name", None), text=event.to_text(), klass=event.__class__.__name__))
        elif isinstance(event, BaseAgentEvent):
            if event.__class__.__name__ == "SelectSpeakerEvent":
                nxt = getattr(event, "next_speakers", None) or getattr(event, "candidate_speakers", None) or []
                names = [str(n) for n in nxt] if isinstance(nxt, (list, tuple)) else ([str(nxt)] if nxt else [])
                bus.publish(make_event("SpeakerSelect", team=getattr(team, "name", None), agent=None, next_speakers=names))


async def main(config_path: str, view: str, initial_task: str | None) -> None:
    # Load config and build team
    cfg_abs = str(Path(config_path).resolve())
    cfg_dir = str(Path(cfg_abs).parent)
    prev_cwd = os.getcwd()
    try:
        os.chdir(cfg_dir)
        cfg = load_multi_agent_config(cfg_abs)
        team, _agents = build_agents_and_team(cfg)
    finally:
        os.chdir(prev_cwd)

    # Event sink
    ts = time.strftime("%Y%m%d_%H%M%S")
    run_dir = Path("runs") / ts
    run_dir.mkdir(parents=True, exist_ok=True)
    get_event_bus().set_jsonl_path(str(run_dir / "events.jsonl"))
    get_event_bus().publish(make_event("RunStart", team=getattr(team, "name", None), agent=None, config_path=config_path, task=initial_task or ""))

    # Optional context hooks
    try:
        install_memory_hooks()
    except Exception:
        pass

    # Theme from YAML
    theme = parse_ui_config_from_yaml(cfg_abs) or Theme()

    # Store and TUI
    store = Store()
    input_queue: asyncio.Queue[str] = asyncio.Queue()

    def get_config_info() -> str:
        try:
            agents = getattr(cfg, "agents", None) or []
            names = [str(getattr(a, "name", "")) for a in agents]
            team_name = getattr(team, "name", "<team>")
            return f"\x1b[36mConfig\x1b[0m: {cfg_abs}\nTeam: {team_name}\nAgents: {', '.join(names) or '(none)'}\nUI Layout: {theme.layout}"
        except Exception:
            return f"Config: {cfg_abs}\nUI Layout: {theme.layout}"

    async def on_user_input(text: str) -> None:
        await input_queue.put(text)

    app = IntegraTUI(store, theme, on_user_input, get_config_info=get_config_info)

    async def reload_config(new_path: str) -> None:
        nonlocal cfg_abs, cfg_dir, cfg, team
        p = str(Path(new_path).resolve())
        d = str(Path(p).parent)
        prev = os.getcwd()
        try:
            os.chdir(d)
            new_cfg = load_multi_agent_config(p)
            new_team, _ = build_agents_and_team(new_cfg)
        finally:
            os.chdir(prev)
        # swap
        cfg_abs, cfg_dir, cfg, team = p, d, new_cfg, new_team
        store.reset()
        get_event_bus().publish(make_event("RunStart", team=getattr(team, "name", None), agent=None, config_path=p, task=""))

    async def consumer() -> None:
        # Initial
        if initial_task:
            await drain_team_stream(team, initial_task)
        # Loop
        while True:
            text = await input_queue.get()
            if text in ("/quit", ":q"):
                break
            if text.startswith("/load "):
                await reload_config(text.split(" ",1)[1].strip())
                continue
            # ignore local commands that TUI handles: /view, /config, /team, /clear, /help
            if text.startswith("/view") or text in {"/config","config","/team","team","/clear","clear","/help","help"}:
                continue
            await drain_team_stream(team, text)

    # Run TUI and consumer concurrently
    await asyncio.gather(app.run_async(), consumer())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TraeIntegra: Rich TUI for Trae×AutoGen Team")
    here = Path(__file__).resolve()
    default_cfg = str(here.parent.parent / "examples" / "configs" / "round_robin_three_agents.yaml")
    parser.add_argument("--config", default=default_cfg)
    parser.add_argument("--view", default="chat", choices=["chat","graph","context"])  # reserved for future switches
    parser.add_argument("--task", default=None)
    args = parser.parse_args()
    # Ensure trae_agent is importable if executed from repo root
    if str(Path("trae-agent").resolve()) not in sys.path:
        sys.path.insert(0, str(Path("trae-agent").resolve()))
    asyncio.run(main(args.config, args.view, args.task))

