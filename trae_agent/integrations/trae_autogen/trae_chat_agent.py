from __future__ import annotations

from dataclasses import replace as dc_replace
import os
import sys
from pathlib import Path
from typing import List, Sequence

# Bootstrap vendored AutoGen paths if requested
if os.environ.get("VENDORED_AUTOGEN", "").strip():
    try:
        here = Path(__file__).resolve()
        added = False
        # Search upwards for vendor package roots in both layouts:
        #  - <repo>/trae-agent/third_party/autogen/python/packages
        #  - <repo>/third_party/autogen/python/packages
        for base in [here.parent, *here.parents]:
            pkg_roots = [
                base / "trae-agent" / "third_party" / "autogen" / "python" / "packages",
                base / "third_party" / "autogen" / "python" / "packages",
            ]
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
            _orig_version = _ilm.version  # type: ignore[attr-defined]
            def _safe_version(name: str) -> str:  # type: ignore
                try:
                    return _orig_version(name)
                except Exception:
                    if name in {"autogen_agentchat", "autogen_core", "autogen_ext"}:
                        return "0.0.0+src"
                    raise
            _ilm.version = _safe_version  # type: ignore[assignment]
        except Exception:
            pass
        # Provide minimal OpenTelemetry stubs if not installed or missing symbols
        _need_stub = False
        try:
            from opentelemetry.trace import Span as _Span  # type: ignore
        except Exception:
            _need_stub = True
        if _need_stub:
            import types as _types
            from contextlib import contextmanager as _ctxmgr
            _otel = _types.ModuleType("opentelemetry")
            _trace = _types.ModuleType("opentelemetry.trace")
            class TracerProvider:  # type: ignore
                def get_tracer(self, name):
                    return get_tracer(name)
            class StatusCode:  # type: ignore
                OK = 0
                ERROR = 1
            class Status:  # type: ignore
                def __init__(self, code, description=None):
                    self.code = code; self.description = description
            class SpanKind:  # type: ignore
                INTERNAL = 0
                CLIENT = 1
                SERVER = 2
                PRODUCER = 3
                CONSUMER = 4
            class Span:  # type: ignore
                def record_exception(self, e):
                    return None
                def set_status(self, status):
                    return None
                def set_attribute(self, key, value):
                    return None
            class _DummySpan(Span):  # type: ignore
                pass
            class Tracer:  # type: ignore
                @_ctxmgr
                def start_as_current_span(self, *args, **kwargs):  # noqa: ANN001
                    yield _DummySpan()
            _Tracer = Tracer  # backwards alias
            def get_tracer(name: str) -> Tracer:  # type: ignore
                return Tracer()
            def set_span_in_context(parent):  # type: ignore
                return None
            _trace.TracerProvider = TracerProvider  # type: ignore[attr-defined]
            _trace.NoOpTracerProvider = TracerProvider  # type: ignore[attr-defined]
            def get_tracer_provider():  # type: ignore
                return TracerProvider()
            _trace.get_tracer_provider = get_tracer_provider  # type: ignore[attr-defined]
            _trace.StatusCode = StatusCode  # type: ignore[attr-defined]
            _trace.Status = Status  # type: ignore[attr-defined]
            _trace.SpanKind = SpanKind  # type: ignore[attr-defined]
            _trace.Span = Span  # type: ignore[attr-defined]
            _trace.Tracer = Tracer  # type: ignore[attr-defined]
            _trace.get_tracer = get_tracer  # type: ignore[attr-defined]
            _trace.set_span_in_context = set_span_in_context  # type: ignore[attr-defined]
            # Additional minimal submodules used by AutoGen telemetry
            _context = _types.ModuleType("opentelemetry.context")
            class Context:  # type: ignore
                pass
            _context.Context = Context  # type: ignore[attr-defined]

            _propagate = _types.ModuleType("opentelemetry.propagate")
            def extract(carrier):  # type: ignore
                return Context()
            _propagate.extract = extract  # type: ignore[attr-defined]

            _trace_propagation = _types.ModuleType("opentelemetry.trace.propagation.tracecontext")
            class TraceContextTextMapPropagator:  # type: ignore
                def inject(self, carrier):
                    return None
            _trace_propagation.TraceContextTextMapPropagator = TraceContextTextMapPropagator  # type: ignore[attr-defined]

            class Link:  # type: ignore
                def __init__(self, span_context=None):
                    self.span_context = span_context
            def get_current_span(context=None):  # type: ignore
                class _S:
                    def get_span_context(self_inner):
                        return object()
                return _S()
            _trace.Link = Link  # type: ignore[attr-defined]
            _trace.get_current_span = get_current_span  # type: ignore[attr-defined]

            _otel.trace = _trace  # type: ignore[attr-defined]
            sys.modules["opentelemetry"] = _otel
            sys.modules["opentelemetry.trace"] = _trace
            sys.modules["opentelemetry.context"] = _context
            sys.modules["opentelemetry.propagate"] = _propagate
            sys.modules["opentelemetry.trace.propagation.tracecontext"] = _trace_propagation
            # util.types stub for AttributeValue/Attributes
            _util = _types.ModuleType("opentelemetry.util")
            class _util_types:  # type: ignore
                AttributeValue = object
                Attributes = dict
            _util.types = _util_types  # type: ignore[attr-defined]
            sys.modules["opentelemetry.util"] = _util
            # --- Fine-grained compatibility shims even when OpenTelemetry is installed ---
            try:
                import opentelemetry.trace as _real_trace  # type: ignore
                if not hasattr(_real_trace, "Link"):
                    class Link:  # type: ignore
                        def __init__(self, span_context=None): self.span_context = span_context
                    _real_trace.Link = Link  # type: ignore[attr-defined]
                if not hasattr(_real_trace, "get_current_span"):
                    def get_current_span(_context=None):  # type: ignore
                        class _S:
                            def get_span_context(self): return object()
                        return _S()
                    _real_trace.get_current_span = get_current_span  # type: ignore[attr-defined]
            except Exception:
                pass
            # Ensure tracecontext propagator module path exists (autogen_core expects this path)
            try:
                import importlib as _il
                _il.import_module("opentelemetry.trace.propagation.tracecontext")  # type: ignore
            except Exception:
                import types as _types2
                _traceprop_mod = _types2.ModuleType("opentelemetry.trace.propagation.tracecontext")
                class TraceContextTextMapPropagator:  # type: ignore
                    def inject(self, _carrier): return None
                _traceprop_mod.TraceContextTextMapPropagator = TraceContextTextMapPropagator  # type: ignore[attr-defined]
                sys.modules["opentelemetry.trace.propagation.tracecontext"] = _traceprop_mod
            # Ensure util.types is available
            try:
                import opentelemetry.util as _util_mod  # type: ignore
                if not hasattr(_util_mod, "types"):
                    class _util_types2:  # type: ignore
                        AttributeValue = object; Attributes = dict
                    _util_mod.types = _util_types2  # type: ignore[attr-defined]
            except Exception:
                try:
                    import types as _types3
                    _util_fallback = _types3.ModuleType("opentelemetry.util")
                    class _util_types3:  # type: ignore
                        AttributeValue = object; Attributes = dict
                    _util_fallback.types = _util_types3  # type: ignore[attr-defined]
                    sys.modules["opentelemetry.util"] = _util_fallback
                except Exception:
                    pass

    except Exception:
        pass

try:
    from autogen_agentchat.agents import BaseChatAgent  # type: ignore[import-not-found]
    from autogen_agentchat.base import Response  # type: ignore[import-not-found]
    from autogen_agentchat.messages import BaseChatMessage, TextMessage  # type: ignore[import-not-found]
    from autogen_core import CancellationToken, Component  # type: ignore[import-not-found]
except Exception as _e:  # pragma: no cover - import guard for runtime envs without AutoGen
    raise ImportError(
        "AutoGen packages not found. Install autogen-core and autogen-agentchat or add"
        " the repo's autogen/python/packages to PYTHONPATH when running examples."
    ) from _e

from pydantic import BaseModel

from trae_agent.agent.trae_agent import TraeAgent
from trae_agent.utils.config import TraeAgentConfig, Config as TraeRootConfig


class TraeChatAgentComponentConfig(BaseModel):
    """Pydantic schema for componentized TraeChatAgent.

    Prefer providing `trae_config_file` (YAML/JSON accepted by TraeRootConfig.create).
    Alternatively, pass `trae_config` as a raw dict matching TraeAgentConfig fields.
    """

    name: str
    project_path: str

    # Optional role specializations
    system_message: str | None = None
    max_steps_override: int | None = None
    allow_mcp: list[str] | None = None
    extra_task_args: dict[str, str] | None = None
    discover_mcp: bool = True

    # Runtime options
    docker_config: dict | None = None

    # How to obtain TraeAgentConfig
    trae_config_file: str | None = None
    trae_config: dict | None = None


class TraeChatAgent(BaseChatAgent, Component[TraeChatAgentComponentConfig]):
    """Trae 驱动的通用 ChatAgent 适配器（中性命名，适配多角色：Planner/Coder/Reviewer/QA）。

    - 保持对现有代码 0 侵入；仅新增在 integrations/trae_autogen 下。
    - 通过 Component 模式支持配置化创建与序列化。
    """

    # ---- Component meta ----
    component_type = "agent"
    component_config_schema = TraeChatAgentComponentConfig
    component_description = "Trae-powered generic ChatAgent adapter for AutoGen"

    def __init__(
        self,
        name: str,
        trae_config: TraeAgentConfig,
        project_path: str,
        *,
        docker_config: dict | None = None,
        allow_mcp: list[str] | None = None,
        system_message: str | None = None,
        max_steps_override: int | None = None,
        extra_task_args: dict[str, str] | None = None,
        discover_mcp: bool = True,
    ) -> None:
        super().__init__(name=name, description="Trae-powered chat agent")

        # Defensive copy to avoid mutating caller-provided config instance
        cfg: TraeAgentConfig = dc_replace(trae_config)
        if max_steps_override is not None:
            cfg.max_steps = max_steps_override
        if allow_mcp is not None:
            cfg.allow_mcp_servers = allow_mcp

        self._trae = TraeAgent(cfg, docker_config=docker_config)
        # Wrap tool executor with an instrumented wrapper for ToolCall events
        try:
            from .events.instrumented_tool_executor import InstrumentedToolExecutor  # type: ignore
            if hasattr(self._trae, "_tool_caller") and not isinstance(getattr(self._trae, "_tool_caller"), InstrumentedToolExecutor):
                self._trae._tool_caller = InstrumentedToolExecutor(self._trae._tool_caller, agent_name=name)  # type: ignore[attr-defined]
        except Exception:
            # Best-effort; do not block if wrapper fails
            pass
        self._project_path = project_path
        self._system_message = system_message  # reserved for future use
        self._extra_task_args = dict(extra_task_args or {})
        self._discover_mcp = discover_mcp

    # ----- Component API -----
    def _to_config(self) -> TraeChatAgentComponentConfig:  # type: ignore[override]
        # 不导出完整 TraeAgentConfig（避免泄露敏感信息）。建议外部持有配置文件路径。
        return TraeChatAgentComponentConfig(
            name=self.name,
            project_path=self._project_path,
            system_message=self._system_message,
            max_steps_override=getattr(self._trae, "_max_steps", None),
            allow_mcp=getattr(self._trae, "allow_mcp_servers", None),
            extra_task_args=self._extra_task_args or None,
            discover_mcp=self._discover_mcp,
            docker_config=getattr(self._trae, "docker_config", None),
            trae_config_file=None,
            trae_config=None,
        )

    @classmethod
    def _from_config(cls, config: TraeChatAgentComponentConfig) -> "TraeChatAgent":  # type: ignore[override]
        # Normalize paths with env expansion and CWD-relative resolution
        project_path = os.path.expandvars(config.project_path)
        if not os.path.isabs(project_path):
            project_path = os.path.abspath(project_path)

        def _resolve_api_keys_inplace(_root_cfg: TraeRootConfig) -> None:
            try:
                providers = getattr(_root_cfg, "model_providers", None)
                if not providers:
                    return
                for _name, prov in providers.items():
                    val = getattr(prov, "api_key", None)
                    # Expand ${ENV_NAME} style placeholders
                    if isinstance(val, str) and val.startswith("${") and val.endswith("}"):
                        env_name = val[2:-1]
                        env_val = os.getenv(env_name)
                        if env_val:
                            prov.api_key = env_val
                    # Provider-based fallback ENV (e.g., GOOGLE_API_KEY)
                    if not getattr(prov, "api_key", None):
                        env_name2 = str(getattr(prov, "provider", "")).upper() + "_API_KEY"
                        env_val2 = os.getenv(env_name2)
                        if env_val2:
                            prov.api_key = env_val2
                    # Special-case alternative env var commonly used for Gemini
                    if (str(getattr(prov, "provider", "")).lower() == "google") and (not getattr(prov, "api_key", None)):
                        alt = os.getenv("GEMINI_API_KEY")
                        if alt:
                            prov.api_key = alt
            except Exception:
                # Best-effort; do not block if anything unexpected happens
                pass

        trae_cfg: TraeAgentConfig | None = None
        if config.trae_config_file:
            cfg_file = os.path.expandvars(config.trae_config_file)
            if not os.path.isabs(cfg_file):
                cfg_file = os.path.abspath(cfg_file)
            root_cfg = TraeRootConfig.create(config_file=cfg_file)
            _resolve_api_keys_inplace(root_cfg)
            if root_cfg.trae_agent is None:
                raise ValueError("trae_config_file provided but no 'trae_agent' section found")
            trae_cfg = root_cfg.trae_agent
        elif config.trae_config:
            try:
                trae_cfg = TraeAgentConfig(**config.trae_config)  # type: ignore[arg-type]
            except Exception as e:
                raise ValueError(f"Invalid inline trae_config: {e}") from e
        else:
            # Fallback to local trae_config.yaml in current working directory
            root_cfg = TraeRootConfig.create(config_file="trae_config.yaml")
            _resolve_api_keys_inplace(root_cfg)
            if root_cfg.trae_agent is None:
                raise ValueError("Default trae_config.yaml missing 'trae_agent' section")
            trae_cfg = root_cfg.trae_agent

        # 2) Construct instance
        return cls(
            name=config.name,
            trae_config=trae_cfg,
            project_path=project_path,
            docker_config=config.docker_config,
            allow_mcp=config.allow_mcp,
            system_message=config.system_message,
            max_steps_override=config.max_steps_override,
            extra_task_args=config.extra_task_args,
            discover_mcp=config.discover_mcp,
        )

    # ----- BaseChatAgent required properties/methods -----
    @property
    def produced_message_types(self) -> Sequence[type[BaseChatMessage]]:
        return (TextMessage,)

    async def on_messages(
        self, messages: Sequence[BaseChatMessage], cancellation_token: CancellationToken
    ) -> Response:
        if getattr(cancellation_token, "is_cancellation_requested", False):
            return Response(chat_message=TextMessage(content="Cancelled", source=self.name))

        task_text = self._select_task(messages)
        extra_args: dict[str, str] = {"project_path": str(self._project_path), "issue": str(task_text)}
        for k, v in self._extra_task_args.items():
            extra_args[str(k)] = str(v)

        # Debug: print agent call context
        if os.getenv("TRAE_AUTOGEN_DEBUG") == "1":
            try:
                print(f"[TraeChatAgent][{self.name}] on_messages: start")
                print(f"[TraeChatAgent][{self.name}] task_text={task_text!r}")
                print(f"[TraeChatAgent][{self.name}] extra_args={extra_args}")
                print(f"[TraeChatAgent][{self.name}] project_path={self._project_path}")
                print(f"[TraeChatAgent][{self.name}] incoming_messages={len(messages)} (show last 5)")
                for m in messages[-5:]:
                    if isinstance(m, TextMessage):
                        snippet = (m.content or "")[:200]
                        print(f"  - [{m.source}] {snippet}")
            except Exception:
                pass

        # Optional: Offline/demo fallback to avoid external LLM calls when key/SSL unavailable
        if os.getenv("TRAE_AUTOGEN_FAKE_LLM") == "1":
            role = (self._extra_task_args or {}).get("role", "agent").lower()
            if role == "planner":
                content = "计划：\n1) 分解任务为子步骤；\n2) 明确产出与交接。"
            elif role == "coder":
                content = "实现要点：\n1) 以最小改动提交；\n2) 添加必要单元测试。"
            elif role == "reviewer":
                content = "改进建议：聚焦可读性与边界条件，避免过度工程。"
            else:
                content = "OK"
            return Response(chat_message=TextMessage(content=content, source=self.name))

        # Emit coarse context update for new task (metadata only)
        try:
            from .events.bus import get_event_bus  # type: ignore
            from .events.normalized_events import make_event  # type: ignore
            get_event_bus().publish(make_event(
                "ContextUpdate", agent=self.name, team=None,
                op="new_task", summary="new task issued", keys=list(extra_args.keys()),
                project_path=str(self._project_path)))
        except Exception:
            pass

        self._trae.new_task(task_text, extra_args)

        # Emit 'Running' state to drive TUI loading animation
        try:
            from trae_agent.integrations.trae_autogen.events.bus import get_event_bus
            from trae_agent.integrations.trae_autogen.events.normalized_events import make_event
            get_event_bus().publish(make_event("StateChange", agent=self.name, team=None, state="Running", success=True))
        except Exception:
            pass

        try:
            if self._discover_mcp and getattr(self._trae, "allow_mcp_servers", None):
                await self._trae.initialise_mcp()
            execution = await self._trae.execute_task()
            if os.getenv("TRAE_AUTOGEN_DEBUG") == "1":
                try:
                    print(f"[TraeChatAgent][{self.name}] execution.agent_state={getattr(execution,'agent_state',None)} success={getattr(execution,'success',None)}")
                    print(f"[TraeChatAgent][{self.name}] steps={len(getattr(execution,'steps',[]) or [])}")
                    for st in getattr(execution, 'steps', []) or []:
                        err = getattr(st, 'error', None)
                        print(f"  - step#{getattr(st,'step_number',None)} state={getattr(getattr(st,'state',None),'name',None)} error={err}")
                        lr = getattr(st, 'llm_response', None)
                        if lr and getattr(lr, 'content', None):
                            preview = (lr.content[:160] + '...') if len(lr.content) > 160 else lr.content
                            print(f"    llm_preview={preview}")
                except Exception:
                    pass
            # Prefer showing most recent non-empty LLM content from steps (scan backwards),
            # then fall back to final_result, else a placeholder.
            result_text = ""
            try:
                steps = getattr(execution, 'steps', []) or []
                for st in reversed(steps):
                    lr = getattr(st, 'llm_response', None)
                    if lr and getattr(lr, 'content', None):
                        candidate = (lr.content or '').strip()
                        if candidate:
                            result_text = candidate
                            break
            except Exception:
                pass
            if not result_text:
                result_text = (execution.final_result or "").strip()
            if not result_text:
                result_text = "Task executed."

            # Emit normalized events (best-effort; do not fail request)
            try:
                from trae_agent.integrations.trae_autogen.events.bus import get_event_bus
                from trae_agent.integrations.trae_autogen.events.normalized_events import make_event
                bus = get_event_bus()
                # State change to Completed
                bus.publish(make_event("StateChange", agent=self.name, team=None,
                                       state="Completed", success=bool(getattr(execution, "success", False))))
                # Step-level model call summaries (limited fields)
                for st in (getattr(execution, 'steps', []) or []):
                    try:
                        lr = getattr(st, 'llm_response', None)
                        content = (getattr(lr, 'content', None) or "").strip() if lr else ""
                        bus.publish(make_event(
                            "ModelCall",
                            agent=self.name,
                            team=None,
                            step_number=getattr(st, 'step_number', None),
                            state=getattr(getattr(st,'state',None), 'name', None),
                            has_content=bool(content),
                            error=str(getattr(st, 'error', "")) if getattr(st, 'error', None) else None,
                        ))
                    except Exception:
                        pass
                # Final emitted message
                bus.publish(make_event("Message", agent=self.name, team=None, text=result_text))
            except Exception:
                pass

            return Response(chat_message=TextMessage(content=result_text, source=self.name))
        finally:
            if hasattr(self._trae, "cleanup_mcp_clients"):
                try:
                    await self._trae.cleanup_mcp_clients()  # type: ignore[func-returns-value]
                except Exception:
                    pass

    async def on_reset(self, _cancellation_token: CancellationToken) -> None:
        return None

    # ----- Helper methods -----
    def _select_task(self, messages: Sequence[BaseChatMessage]) -> str:
        """Condense recent context to a succinct subtask to avoid token bloat."""
        history_hint: List[str] = []
        for m in messages[-5:]:
            if isinstance(m, TextMessage):
                snippet = (m.content or "")[:200]
                history_hint.append(f"[{m.source}] {snippet}")
        for m in reversed(messages):
            if isinstance(m, TextMessage) and m.source != self.name:
                base = (m.content or "").strip()
                hint = "\n\nContext:\n" + "\n".join(history_hint[-3:]) if history_hint else ""
                return base + hint
        return "Please complete the assigned subtask."
