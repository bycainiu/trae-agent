# Bootstrap: add all vendored AutoGen packages/*/src paths (relative to submodule) without importing trae_agent
import os, sys, pathlib
_here = pathlib.Path(__file__).resolve()
if os.getenv("VENDORED_AUTOGEN", "1") == "1":
    _added = False
    for _p in [_here.parent, *_here.parents]:
        for _base in ( _p / "third_party" / "autogen", _p / "autogen" ):
            _pkg_root = _base / "python" / "packages"
            if _pkg_root.exists():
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
import types
import pytest

try:
    from autogen_agentchat.agents import BaseChatAgent
    from autogen_agentchat.base import Response
    from autogen_agentchat.messages import BaseChatMessage, TextMessage
    from autogen_agentchat.conditions import MaxMessageTermination
    from autogen_agentchat.teams import RoundRobinGroupChat
    from autogen_core import CancellationToken
except Exception as _e:
    pytest.skip("AutoGen packages not available; set PYTHONPATH to autogen/python/packages", allow_module_level=True)

# Load adapter module directly by path to avoid importing full trae_agent package during tests
import importlib.util as _ilu
_adapter_path = None
for _p in [_here.parent, *_here.parents]:
    cand = _p / "trae_agent" / "integrations" / "trae_autogen" / "trae_coder_agent.py"
    if cand.exists():
        _adapter_path = cand; break
assert _adapter_path is not None, "trae_coder_agent.py not found"
_spec = _ilu.spec_from_file_location("trae_coder_agent", str(_adapter_path))
_mod = _ilu.module_from_spec(_spec); assert _spec and _spec.loader; _spec.loader.exec_module(_mod)  # type: ignore[arg-type]
TraeCoderAgent = _mod.TraeCoderAgent  # type: ignore[attr-defined]

from trae_agent.utils.config import ModelConfig, ModelProvider, TraeAgentConfig


class _Planner(BaseChatAgent):
    def __init__(self):
        super().__init__("planner", description="plan")

    @property
    def produced_message_types(self):
        return (TextMessage,)

    async def on_messages(self, messages: list[BaseChatMessage], cancellation_token: CancellationToken) -> Response:
        return Response(chat_message=TextMessage(content="Do it", source=self.name))

    async def on_reset(self, cancellation_token: CancellationToken):
        return None


def _make_cfg() -> TraeAgentConfig:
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


@pytest.mark.asyncio
async def test_round_robin_with_coder_monkeypatched():
    planner = _Planner()
    coder = TraeCoderAgent("coder", trae_config=_make_cfg(), project_path=".")

    class _FakeExec:
        final_result = "ok"
        success = True

    async def _fake_execute_task():
        return _FakeExec()

    coder._trae.execute_task = _fake_execute_task  # type: ignore[assignment]

    term = MaxMessageTermination(3)
    team = RoundRobinGroupChat([planner, coder], termination_condition=term)

    # Just ensure it can run without raising
    stream = team.run_stream(task="do something")
    async for _ in stream:  # exhaust stream
        pass

