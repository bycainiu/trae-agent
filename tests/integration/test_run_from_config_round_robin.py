# Bootstrap: add all vendored AutoGen packages/*/src paths (copy from existing adapter test)
import os, sys, pathlib
_here = pathlib.Path(__file__).resolve()
# Always bootstrap vendored AutoGen paths and stubs when running tests
if True:
    _added = False
    for _p in [_here.parent, *_here.parents]:
        for _base in (
            _p / "trae-agent" / "third_party" / "autogen",
            _p / "third_party" / "autogen",
            _p / "autogen",
        ):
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
            class _TracerProvider:
                def get_tracer(self, name):
                    return _get_tracer(name)
            class _Tracer: ...
            class _Span: ...
            class _SpanKind:
                INTERNAL = 0
                CLIENT = 1
                SERVER = 2
                PRODUCER = 3
                CONSUMER = 4
            class _Status:
                def __init__(self, code, desc=None): self.code, self.desc = code, desc
            class _StatusCode:
                ERROR = 1
            _trace.TracerProvider = _TracerProvider  # type: ignore[attr-defined]
            _trace.NoOpTracerProvider = _TracerProvider  # type: ignore[attr-defined]
            def _get_tracer_provider():
                return _TracerProvider()
            _trace.get_tracer_provider = _get_tracer_provider  # type: ignore[attr-defined]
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
            # Minimal context/propagate/tracecontext stubs
            _context = _tmod.ModuleType('opentelemetry.context')
            class _Context: ...
            _context.Context = _Context  # type: ignore[attr-defined]
            _propagate = _tmod.ModuleType('opentelemetry.propagate')
            def _extract(carrier): return _Context()
            _propagate.extract = _extract  # type: ignore[attr-defined]
            _traceprop = _tmod.ModuleType('opentelemetry.trace.propagation.tracecontext')
            class _TraceContextTextMapPropagator:
                def inject(self, carrier): return None
            _traceprop.TraceContextTextMapPropagator = _TraceContextTextMapPropagator  # type: ignore[attr-defined]
            class _Link:
                def __init__(self, span_context=None): self.span_context = span_context
            def _get_current_span(context=None):
                class _S:
                    def get_span_context(self_inner): return object()
                return _S()
            _trace.Link = _Link  # type: ignore[attr-defined]
            _trace.get_current_span = _get_current_span  # type: ignore[attr-defined]
            _ot.trace = _trace  # type: ignore[attr-defined]
            _trace.get_tracer = _get_tracer  # type: ignore[attr-defined]
            _trace.set_span_in_context = _set_span_in_context  # type: ignore[attr-defined]
            sys.modules['opentelemetry'] = _ot
            sys.modules['opentelemetry.trace'] = _trace
            sys.modules['opentelemetry.context'] = _context
            sys.modules['opentelemetry.propagate'] = _propagate
            sys.modules['opentelemetry.trace.propagation.tracecontext'] = _traceprop
            # util.types stub
            _util = _tmod.ModuleType('opentelemetry.util')
            class _types: ...
            # Minimal attributes API used in autogen_core
            _types.AttributeValue = object  # type: ignore[attr-defined]
            _types.Attributes = dict  # type: ignore[attr-defined]
            _util.types = _types  # type: ignore[attr-defined]
            sys.modules['opentelemetry.util'] = _util
            # jsonref minimal stub
            if 'jsonref' not in sys.modules:
                _jsonref = _tmod.ModuleType('jsonref')
                def replace_refs(obj, *a, **k):
                    return obj
                _jsonref.replace_refs = replace_refs  # type: ignore[attr-defined]
                sys.modules['jsonref'] = _jsonref
    except Exception:
        pass

import pytest

try:
    from autogen_agentchat.conditions import MaxMessageTermination
except Exception as _e:
    print("[DEBUG] autogen import failed:", repr(_e))
    import traceback; traceback.print_exc()
    pytest.skip("AutoGen packages not available; set PYTHONPATH to autogen/python/packages", allow_module_level=True)

from trae_agent.integrations.trae_autogen.config import (
    MultiAgentConfig,
    TeamConfig,
)
from trae_agent.integrations.trae_autogen.trae_chat_agent import TraeChatAgentComponentConfig
from trae_agent.integrations.trae_autogen.factory import build_agents_and_team


@pytest.mark.asyncio
async def test_build_and_run_round_robin_from_config(monkeypatch):
    # Resolve repo root for a portable project_path and trae_config.yaml
    repo_root = None
    for p in [_here.parent, *_here.parents]:
        cand = p / "trae-agent" / "trae_config.yaml"
        if cand.exists():
            repo_root = p
            break
    assert repo_root is not None
    trae_cfg_path = str(repo_root / "trae-agent" / "trae_config.yaml")

    agents = [
        TraeChatAgentComponentConfig(
            name="planner",
            project_path=str(repo_root),
            system_message="Plan it",
            allow_mcp=[],
            extra_task_args={"role": "planner"},
            discover_mcp=False,
            trae_config_file=trae_cfg_path,
        ),
        TraeChatAgentComponentConfig(
            name="worker",
            project_path=str(repo_root),
            system_message="Do it",
            allow_mcp=[],
            extra_task_args={"role": "worker"},
            discover_mcp=False,
            trae_config_file=trae_cfg_path,
        ),
    ]
    team_cfg = TeamConfig(type="round_robin")
    cfg = MultiAgentConfig(agents=agents, team=team_cfg)

    team, agents_obj = build_agents_and_team(cfg)

    # Monkeypatch each agent's execution to avoid external calls
    class _FakeExec:
        final_result = "ok"
        success = True

    async def _fake_exec():
        return _FakeExec()

    for a in agents_obj:
        if hasattr(a, "_trae"):
            a._trae.execute_task = _fake_exec  # type: ignore[attr-defined]

    # Run briefly with a termination condition via message mention
    async for _ in team.run_stream(task="say hello then TERMINATE"):
        pass

