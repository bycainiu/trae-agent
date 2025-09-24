# Bootstrap: add all vendored AutoGen packages/*/src paths (relative to submodule) without importing trae_agent
import os, sys, pathlib
_here = pathlib.Path(__file__).resolve()
if os.getenv("VENDORED_AUTOGEN", "1") == "1":
    _added = False
    for _p in [_here.parent, *_here.parents]:
        for _base in ( _p / "third_party" / "autogen", _p / "autogen" ):
            _pkg_root = _base / "python" / "packages"
            if _pkg_root.exists():
                # Insert each packages/*/src into sys.path
                try:
                    for _child in _pkg_root.iterdir():
                        _src = _child / "src"
                        if _src.exists():
                            sys.path.insert(0, str(_src))
                    _added = True
                    break
                except Exception:
                    pass
        if _added:
            break
    # Shim package metadata when running from source (no dist-info present)
    try:
        import importlib.metadata as _imd  # type: ignore
        _PNF = getattr(_imd, "PackageNotFoundError", Exception)
        _orig_ver = _imd.version
        def _ver(name: str) -> str:  # type: ignore[override]
            try:
                return _orig_ver(name)
            except _PNF:
                if name in {"autogen_agentchat", "autogen_core", "autogen_ext"}:
                    return "0.0.0"
                raise
        _imd.version = _ver  # type: ignore[assignment]
    except Exception:
        pass
    # Provide minimal stubs for optional deps used by autogen_core when running from source
    try:
        import types as _tmod
        if 'opentelemetry.trace' not in sys.modules:
            _ot = _tmod.ModuleType('opentelemetry')
            _trace = _tmod.ModuleType('opentelemetry.trace')
            class _TracerProvider: ...
            class _Tracer: ...
            class _Span: ...
            class _SpanKind:
                INTERNAL = 0
                CLIENT = 1
            class _Status:
                def __init__(self, code, desc=None): self.code, self.desc = code, desc
            class _StatusCode:
                ERROR = 1
            _trace.TracerProvider = _TracerProvider  # type: ignore[attr-defined]
            _trace.Tracer = _Tracer
            _trace.Span = _Span
            _trace.SpanKind = _SpanKind
            _trace.Status = _Status
            _trace.StatusCode = _StatusCode
            def _get_tracer(name):
                class _DummyTracer:
                    def start_as_current_span(self, *a, **k):
                        class _CM:
                            def __enter__(self): return _Span()
                            def __exit__(self, *exc): return False
                        return _CM()
                return _DummyTracer()
            def _set_span_in_context(parent): return None
            _ot.trace = _trace  # type: ignore[attr-defined]
            _trace.get_tracer = _get_tracer  # type: ignore[attr-defined]
            _trace.set_span_in_context = _set_span_in_context  # type: ignore[attr-defined]
            sys.modules['opentelemetry'] = _ot
            sys.modules['opentelemetry.trace'] = _trace
    except Exception:
        pass

import asyncio
from typing import Sequence, AsyncGenerator

try:
    from autogen_agentchat.agents import BaseChatAgent
    from autogen_agentchat.base import Response
    from autogen_agentchat.messages import BaseAgentEvent, BaseChatMessage, TextMessage
    from autogen_agentchat.conditions import MaxMessageTermination
    from autogen_agentchat.teams import RoundRobinGroupChat
    from autogen_agentchat.ui import Console
    from autogen_core import CancellationToken
except Exception as _e:
    raise ImportError("AutoGen packages not found. Set PYTHONPATH to autogen/python/packages or install packages.") from _e

# Load adapter directly from file to avoid importing full trae_agent package during demos
import importlib.util as _ilu, types as _types
_adapter_path = (_here.parent / "trae_chat_agent.py").resolve()
_spec = _ilu.spec_from_file_location("trae_chat_agent", str(_adapter_path))
_mod = _ilu.module_from_spec(_spec); assert _spec and _spec.loader; _spec.loader.exec_module(_mod)  # type: ignore[arg-type]
TraeChatAgent = _mod.TraeChatAgent  # type: ignore[attr-defined]

from trae_agent.utils.config import ModelConfig, ModelProvider, TraeAgentConfig


class DummyPlanner(BaseChatAgent):
    def __init__(self):
        super().__init__("planner", description="Plans next coding step for coder")

    @property
    def produced_message_types(self) -> Sequence[type[BaseChatMessage]]:
        return (TextMessage,)

    async def on_messages(self, messages: Sequence[BaseChatMessage], cancellation_token: CancellationToken) -> Response:
        return Response(chat_message=TextMessage(content="Please implement the subtask: write a simple function.", source=self.name))

    async def on_messages_stream(self, messages: Sequence[BaseChatMessage], cancellation_token: CancellationToken) -> AsyncGenerator[BaseAgentEvent | BaseChatMessage | Response, None]:
        yield TextMessage(content="Planning...", source=self.name)
        yield Response(chat_message=TextMessage(content="Please implement the subtask: write a simple function.", source=self.name))

    async def on_reset(self, cancellation_token: CancellationToken) -> None:
        return None


class DummyReviewer(BaseChatAgent):
    def __init__(self):
        super().__init__("reviewer", description="Approves when coder responds")

    @property
    def produced_message_types(self) -> Sequence[type[BaseChatMessage]]:
        return (TextMessage,)

    async def on_messages(self, messages: Sequence[BaseChatMessage], cancellation_token: CancellationToken) -> Response:
        # Approve after seeing any coder output
        return Response(chat_message=TextMessage(content="APPROVE", source=self.name))

    async def on_reset(self, cancellation_token: CancellationToken) -> None:
        return None


def _make_trae_config() -> TraeAgentConfig:
    provider = ModelProvider(api_key="DUMMY", provider="openai", base_url=None, api_version=None)
    model = ModelConfig(
        model="gpt-4o-mini",
        model_provider=provider,
        temperature=0.0,
        top_p=1.0,
        top_k=1,
        parallel_tool_calls=False,
        max_retries=0,
        max_tokens=4096,
        supports_tool_calling=True,
        candidate_count=None,
        stop_sequences=None,
        max_completion_tokens=None,
    )
    return TraeAgentConfig(
        allow_mcp_servers=[],
        mcp_servers_config={},
        max_steps=1,
        model=model,
        tools=["bash", "str_replace_based_edit_tool", "sequentialthinking", "task_done"],
        enable_lakeview=False,
    )


async def main() -> None:
    planner = DummyPlanner()
    reviewer = DummyReviewer()

    trae_cfg = _make_trae_config()
    coder = TraeChatAgent("coder", trae_config=trae_cfg, project_path=r"D:\\path\\to\\repo")

    # Monkeypatch Trae execution to avoid real LLM/tools for this demo
    class _FakeExec:
        final_result = "Implemented function foo() successfully."
        success = True

    async def _fake_execute_task():
        return _FakeExec()

    coder._trae.execute_task = _fake_execute_task  # type: ignore[assignment]

    termination = MaxMessageTermination(6)
    team = RoundRobinGroupChat([planner, coder, reviewer], termination_condition=termination)

    stream = team.run_stream(task="Implement a simple function.")
    await Console(stream)


if __name__ == "__main__":
    asyncio.run(main())

