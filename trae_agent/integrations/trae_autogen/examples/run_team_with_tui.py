from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from pathlib import Path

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
            # Fallback for vendored autogen packages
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
from trae_agent.integrations.trae_autogen.tui.app import SimpleTUI
from trae_agent.integrations.trae_autogen.tui.config import Theme, parse_ui_config_from_yaml
from trae_agent.integrations.trae_autogen.tui.export import write_transcript_md


async def main(config_path: str, task: str, view: str) -> None:
    cfg_abs = str(Path(config_path).resolve())
    cfg_dir = str(Path(cfg_abs).parent)
    prev_cwd = os.getcwd()
    try:
        os.chdir(cfg_dir)
        cfg = load_multi_agent_config(cfg_abs)
        team, _agents = build_agents_and_team(cfg)
    finally:
        os.chdir(prev_cwd)

    # Init EventBus sink
    ts = time.strftime("%Y%m%d_%H%M%S")
    run_dir = Path("runs") / ts
    run_dir.mkdir(parents=True, exist_ok=True)
    get_event_bus().set_jsonl_path(str(run_dir / "events.jsonl"))
    get_event_bus().publish(make_event("RunStart", team=getattr(team, "name", None), agent=None, config_path=config_path, task=task))

    # Install optional context hooks (best-effort)
    try:
        install_memory_hooks()
    except Exception:
        pass

    # Start TUI (with optional theme from config UI section)
    theme = parse_ui_config_from_yaml(cfg_abs) or Theme()
    initial_view = view or theme.layout
    store = Store()
    app = SimpleTUI(store, interval_sec=0.5, show=initial_view, theme=theme)
    tui_task = asyncio.create_task(app.run())

    # Drain team stream and publish normalized events
    try:
        async for event in team.run_stream(task=task):
            if isinstance(event, Response):
                cm = event.chat_message
                get_event_bus().publish(make_event("Message", agent=str(cm.source) if cm.source else None, team=getattr(team, "name", None), text=cm.to_text()))
            elif isinstance(event, TaskResult):
                get_event_bus().publish(make_event("TaskResult", team=getattr(team, "name", None), agent=None, stop_reason=str(event.stop_reason), message_count=len(event.messages)))
                break
            elif isinstance(event, BaseChatMessage):
                if isinstance(event, ModelClientStreamingChunkEvent):
                    # skip streaming chunks in TUI for now
                    pass
                else:
                    get_event_bus().publish(make_event("Message", agent=str(event.source) if event.source else None, team=getattr(team, "name", None), text=event.to_text(), klass=event.__class__.__name__))
            elif isinstance(event, BaseAgentEvent):
                if event.__class__.__name__ == "SelectSpeakerEvent":
                    nxt = getattr(event, "next_speakers", None) or getattr(event, "candidate_speakers", None) or []
                    names = [str(n) for n in nxt] if isinstance(nxt, (list, tuple)) else ([str(nxt)] if nxt else [])
                    get_event_bus().publish(make_event("SpeakerSelect", team=getattr(team, "name", None), agent=None, next_speakers=names))
    finally:
        app.stop()
        try:
            await asyncio.wait_for(tui_task, timeout=2.0)
        except asyncio.TimeoutError:
            tui_task.cancel()
        # Export transcript
        snap = store.snapshot(last=1000)
        write_transcript_md(run_dir / "transcript.md", snap, theme)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run team with Simple TUI (no external deps)")
    here = Path(__file__).resolve()
    default_cfg = str(here.parent / "configs" / "round_robin_three_agents.yaml")
    parser.add_argument("--config", default=default_cfg)
    parser.add_argument("--task", required=True)
    parser.add_argument("--view", default="chat", choices=["chat","graph","context"])
    args = parser.parse_args()
    asyncio.run(main(args.config, args.task, args.view))

