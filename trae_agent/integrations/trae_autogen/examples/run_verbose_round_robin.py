from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from pathlib import Path
from typing import Any

# Optional bootstrap for vendored AutoGen when running from source
if not os.environ.get("VENDORED_AUTOGEN"):
    os.environ["VENDORED_AUTOGEN"] = "1"

here = Path(__file__).resolve()
# Add all */autogen/*/src paths to sys.path if present
for base in [here.parent, *here.parents]:
    pkg_roots = [
        base / "trae-agent" / "third_party" / "autogen" / "python" / "packages",
        base / "third_party" / "autogen" / "python" / "packages",
    ]
    added = False
    for pkgs in pkg_roots:
        if pkgs.exists():
            for child in pkgs.iterdir():
                src = child / "src"
                if src.exists():
                    pstr = str(src)
                    if pstr not in sys.path:
                        sys.path.insert(0, pstr)
                        added = True
            break
    if added:
        break

# Shim importlib.metadata.version for src checkouts without dist-info
try:
    import importlib.metadata as _ilm  # type: ignore
    _orig_v = _ilm.version  # type: ignore[attr-defined]
    def _safe_version(name: str) -> str:  # type: ignore
        try:
            return _orig_v(name)
        except Exception:
            if name in {"autogen_agentchat", "autogen_core", "autogen_ext"}:
                return "0.0.0+src"
            raise
    _ilm.version = _safe_version  # type: ignore[assignment]
except Exception:
    pass

# Disable runtime tracing to avoid optional deps
os.environ.setdefault("AUTOGEN_DISABLE_RUNTIME_TRACING", "true")

# Ensure Requests/SSL trust store (fixes SSL EOF on some Windows/Corp envs)
try:
    import certifi  # type: ignore
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    os.environ.setdefault("REQUESTS_CA_BUNDLE", certifi.where())
except Exception:
    pass

# Fallback: map GEMINI_API_KEY -> GOOGLE_API_KEY if the latter is missing
if not os.environ.get("GOOGLE_API_KEY") and os.environ.get("GEMINI_API_KEY"):
    os.environ["GOOGLE_API_KEY"] = os.environ["GEMINI_API_KEY"]

# Minimal OpenTelemetry soft stub (only if package missing)
_need_stub = False
try:
    from opentelemetry.trace import Span as _Span  # type: ignore
except Exception:
    _need_stub = True
if _need_stub:
    import types as _types
    from contextlib import contextmanager as _ctx
    _otel = _types.ModuleType("opentelemetry")
    _trace = _types.ModuleType("opentelemetry.trace")
    class StatusCode: OK = 0; ERROR = 1  # type: ignore
    class Status:  # type: ignore
        def __init__(self, code, description=None): self.code=code; self.description=description
    class SpanKind:  # type: ignore
        INTERNAL=0; CLIENT=1; SERVER=2; PRODUCER=3; CONSUMER=4
    class Span:  # type: ignore
        def record_exception(self, e): return None
        def set_status(self, status): return None
        def set_attribute(self, k, v): return None
    class _DummySpan(Span): pass
    class Tracer:  # type: ignore
        @_ctx
        def start_as_current_span(self, *args, **kwargs):
            yield _DummySpan()
    def get_tracer(name:str) -> Tracer: return Tracer()  # type: ignore
    class TracerProvider:  # type: ignore
        def get_tracer(self, name): return get_tracer(name)
    def get_tracer_provider(): return TracerProvider()  # type: ignore
    def set_span_in_context(parent): return None  # type: ignore
    class Link:  # type: ignore
        def __init__(self, span_context=None): self.span_context=span_context
    def get_current_span(context=None):  # type: ignore
        class _S:
            def get_span_context(self): return object()
        return _S()
    _trace.TracerProvider = TracerProvider  # type: ignore[attr-defined]
    _trace.NoOpTracerProvider = TracerProvider  # type: ignore[attr-defined]
    _trace.get_tracer_provider = get_tracer_provider  # type: ignore[attr-defined]
    _trace.get_tracer = get_tracer  # type: ignore[attr-defined]
    _trace.set_span_in_context = set_span_in_context  # type: ignore[attr-defined]
    _trace.SpanKind = SpanKind  # type: ignore[attr-defined]
    _trace.Span = Span  # type: ignore[attr-defined]
    _trace.Tracer = Tracer  # type: ignore[attr-defined]
    _trace.Status = Status  # type: ignore[attr-defined]
    _trace.StatusCode = StatusCode  # type: ignore[attr-defined]
    _trace.Link = Link  # type: ignore[attr-defined]
    _trace.get_current_span = get_current_span  # type: ignore[attr-defined]
    _context = _types.ModuleType("opentelemetry.context")
    class Context: ...  # type: ignore
    _context.Context = Context  # type: ignore[attr-defined]
    _propagate = _types.ModuleType("opentelemetry.propagate")
    def extract(carrier): return Context()  # type: ignore
    _propagate.extract = extract  # type: ignore[attr-defined]
    _traceprop = _types.ModuleType("opentelemetry.trace.propagation.tracecontext")
    class TraceContextTextMapPropagator:  # type: ignore
        def inject(self, carrier): return None
    _traceprop.TraceContextTextMapPropagator = TraceContextTextMapPropagator  # type: ignore[attr-defined]
    _util = _types.ModuleType("opentelemetry.util")
    class _util_types: AttributeValue = object; Attributes = dict  # type: ignore
    _util.types = _util_types  # type: ignore[attr-defined]
    sys.modules["opentelemetry"] = _otel
    sys.modules["opentelemetry.trace"] = _trace
    sys.modules["opentelemetry.context"] = _context
    sys.modules["opentelemetry.propagate"] = _propagate
    sys.modules["opentelemetry.trace.propagation.tracecontext"] = _traceprop
    sys.modules["opentelemetry.util"] = _util

from autogen_agentchat.messages import BaseAgentEvent, BaseChatMessage, ModelClientStreamingChunkEvent
from autogen_agentchat.base import Response, TaskResult

from trae_agent.integrations.trae_autogen.factory import (
    load_multi_agent_config,
    build_agents_and_team,
)


# ---- ANSI color helpers (no extra deps) ----
RESET = "\033[0m"; BOLD = "\033[1m"; DIM = "\033[90m"
FG = {
    "user": "\033[36m",        # cyan
    "planner": "\033[32m",     # green
    "coder": "\033[33m",       # yellow
    "reviewer": "\033[35m",    # magenta
    "system": "\033[34m",      # blue
    "event": "\033[94m",       # light blue
}

def _norm_role(name: str|None) -> str:
    n = (name or "").lower()
    if n in ("user", "planner", "coder", "reviewer"): return n
    return "system" if n else "system"

def _c(txt: str, color: str) -> str:
    return f"{color}{txt}{RESET}"

def _cr(txt: str, role: str|None) -> str:
    return _c(txt, FG.get(_norm_role(role), FG["system"]))

def _banner(title: str, subtitle1: str|None=None, subtitle2: str|None=None) -> None:
    line = _c("="*50, DIM)
    print(line)
    print(_c(title, BOLD))
    if subtitle1: print(_c(subtitle1, DIM))
    if subtitle2: print(_c(subtitle2, DIM))
    print(line)

def _list_roles(names: list[str]) -> str:
    return ", ".join(_cr(n, n) for n in names)

def _to_text(msg: BaseChatMessage) -> str:
    try:
        return msg.to_text()
    except Exception:
        # Fallback best-effort
        return getattr(msg, "content", "<no content>") or "<empty>"


async def main(config_path: str, task: str) -> None:
    cfg_abs = str(Path(config_path).resolve())
    cfg_dir = str(Path(cfg_abs).parent)
    prev_cwd = os.getcwd()
    try:
        os.chdir(cfg_dir)
        cfg = load_multi_agent_config(cfg_abs)
        team, _agents = build_agents_and_team(cfg)
    finally:
        os.chdir(prev_cwd)

    _banner("VERBOSE RUN (RoundRobin)", f"Config: {config_path}", f"Task:   {task}")

    # Initialize EventBus JSONL sink (runs/{ts}/events.jsonl)
    try:
        from trae_agent.integrations.trae_autogen.events.bus import get_event_bus
        from trae_agent.integrations.trae_autogen.events.normalized_events import make_event
        ts = time.strftime("%Y%m%d_%H%M%S")
        run_dir = Path("runs") / ts
        (run_dir).mkdir(parents=True, exist_ok=True)
        get_event_bus().set_jsonl_path(str(run_dir / "events.jsonl"))
        # Write a run-start marker
        get_event_bus().publish(make_event("RunStart", team=getattr(team, "name", None), agent=None, config_path=config_path, task=task))
    except Exception:
        pass

    count = 0
    speakers_seen: set[str] = set()
    async for event in team.run_stream(task=task):
        count += 1
        # Hard guard to avoid runaway loops under provider failures
        if count > 200:
            print("[Warn] Too many events (>200). Stopping to avoid infinite loop.")
            break

        # Response or TaskResult
        if isinstance(event, Response):
            cm = event.chat_message
            print(f"{_c('[Response]', BOLD)} {_cr(str(cm.source), cm.source)}\n{_to_text(cm)}\n")
            try:
                from trae_agent.integrations.trae_autogen.events.bus import get_event_bus
                from trae_agent.integrations.trae_autogen.events.normalized_events import make_event
                get_event_bus().publish(make_event("Message", agent=str(cm.source) if cm.source else None, team=getattr(team, "name", None), text=_to_text(cm)))
            except Exception:
                pass
            if cm.source and str(cm.source).lower() != "user":
                speakers_seen.add(str(cm.source))
            if len(speakers_seen) >= 3:
                print("[Info] Observed 3 distinct agent speakers.")
        elif isinstance(event, TaskResult):
            print(f"[TaskResult stop_reason={event.stop_reason}] messages={len(event.messages)}")
            try:
                from trae_agent.integrations.trae_autogen.events.bus import get_event_bus
                from trae_agent.integrations.trae_autogen.events.normalized_events import make_event
                get_event_bus().publish(make_event("TaskResult", team=getattr(team, "name", None), agent=None, stop_reason=str(event.stop_reason), message_count=len(event.messages)))
            except Exception:
                pass
            break
        # Base chat messages / events
        elif isinstance(event, BaseChatMessage):
            if isinstance(event, ModelClientStreamingChunkEvent):
                # stream chunk
                print(event.to_text(), end="", flush=True)
            else:
                print(f"{_c('[' + event.__class__.__name__ + ']', FG['event'])} from {_cr(str(event.source), event.source)}\n{_to_text(event)}\n")
                try:
                    from trae_agent.integrations.trae_autogen.events.bus import get_event_bus
                    from trae_agent.integrations.trae_autogen.events.normalized_events import make_event
                    get_event_bus().publish(make_event("Message", agent=str(event.source) if event.source else None, team=getattr(team, "name", None), text=_to_text(event), klass=event.__class__.__name__))
                except Exception:
                    pass
                if event.source and str(event.source).lower() != "user":
                    speakers_seen.add(str(event.source))
                if len(speakers_seen) >= 3:
                    print("[Info] Observed 3 distinct agent speakers (via chat messages). Waiting for TaskResult...")
        elif isinstance(event, BaseAgentEvent):
            # Structured agent events (speaker rotation highlighted)
            try:
                if event.__class__.__name__ == "SelectSpeakerEvent":
                    nxt = getattr(event, "next_speakers", None) or getattr(event, "candidate_speakers", None) or []
                    names = [str(n) for n in nxt] if isinstance(nxt, (list, tuple)) else ([str(nxt)] if nxt else [])
                    if names and any(n.strip() for n in names):
                        print(f"{_c('[SelectSpeaker]', FG['event'])} next = {_list_roles(names)}")
                        try:
                            from trae_agent.integrations.trae_autogen.events.bus import get_event_bus
                            from trae_agent.integrations.trae_autogen.events.normalized_events import make_event
                            get_event_bus().publish(make_event("SpeakerSelect", team=getattr(team, "name", None), agent=None, next_speakers=names))
                        except Exception:
                            pass
                    else:
                        # Fallback to event text if attribute not present
                        print(f"{_c('[SelectSpeaker]', FG['event'])} {event.to_text()}")
                else:
                    src = str(getattr(event, 'source', '?'))
                    print(f"{_c('[' + event.__class__.__name__ + ']', FG['event'])} from {_cr(src, src)}\n{event.to_text()}\n")
            except Exception:
                src = str(getattr(event, 'source', '?'))
                print(f"{_c('[' + event.__class__.__name__ + ']', FG['event'])} from {_cr(src, src)} <event>")
    print(f"[Done] processed {count} events.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verbose round-robin runner that prints every message/event")
    default_cfg = str(here.parent / "configs" / "round_robin_three_agents.yaml")
    parser.add_argument("--config", default=default_cfg, help="Path to YAML/JSON config (default: examples/configs/round_robin_three_agents.yaml)")
    parser.add_argument("--task", required=True, help="The initial user task text")
    args = parser.parse_args()

    asyncio.run(main(args.config, args.task))

