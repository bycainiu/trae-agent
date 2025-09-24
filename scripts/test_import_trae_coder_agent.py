import sys, pathlib, importlib.util
root = pathlib.Path(__file__).resolve().parents[1]
# 1) Inject vendored autogen packages/*/src paths
added=False
for base in (root/'third_party'/'autogen', root/'autogen'):
    pkg_root = base/'python'/'packages'
    if pkg_root.exists():
        for child in pkg_root.iterdir():
            src = child/'src'
            if src.exists():
                sys.path.insert(0, str(src))
        added=True
        break
print('Added src paths:', added)
# 2) Shim metadata for source checkouts
import importlib.metadata as im
PNF = getattr(im, 'PackageNotFoundError', Exception)
_orig = im.version

def _ver(name:str)->str:
    try:
        return _orig(name)
    except PNF:
        if name in {'autogen_agentchat','autogen_core','autogen_ext'}:
            return '0.0.0'
        raise
im.version = _ver
# 3) Shim minimal opentelemetry API used by autogen_core
import types as t
if 'opentelemetry.trace' not in sys.modules:
    ot = t.ModuleType('opentelemetry')
    trace = t.ModuleType('opentelemetry.trace')
    class TracerProvider: pass
    class Tracer: pass
    class Span: pass
    class SpanKind:
        INTERNAL=0; CLIENT=1
    class Status:
        def __init__(self, code, desc=None): self.code, self.desc = code, desc
    class StatusCode:
        ERROR=1
    def get_tracer(name):
        class _DummyTracer:
            def start_as_current_span(self, *a, **k):
                class _CM:
                    def __enter__(self): return Span()
                    def __exit__(self, *exc): return False
                return _CM()
        return _DummyTracer()
    def set_span_in_context(parent): return None
    trace.TracerProvider=TracerProvider
    trace.Tracer=Tracer
    trace.Span=Span
    trace.SpanKind=SpanKind
    trace.Status=Status
    trace.StatusCode=StatusCode
    trace.get_tracer=get_tracer
    trace.set_span_in_context=set_span_in_context
    ot.trace = trace
    sys.modules['opentelemetry']=ot
    sys.modules['opentelemetry.trace']=trace
# 4) Verify autogen imports first
try:
    from autogen_agentchat.agents import BaseChatAgent  # noqa: F401
    from autogen_agentchat.base import Response  # noqa: F401
    from autogen_agentchat.messages import BaseChatMessage, TextMessage  # noqa: F401
    from autogen_core import CancellationToken  # noqa: F401
    print('AutoGen imports OK')
except Exception as e:
    import traceback; traceback.print_exc()
    raise SystemExit(f'AutoGen imports failed: {e}')
# 5) Import adapter module by path (avoid heavy trae_agent package import at top-level)
adapter_path = root/'trae_agent'/'integrations'/'trae_autogen'/'trae_coder_agent.py'
spec = importlib.util.spec_from_file_location('trae_coder_agent', str(adapter_path))
mod = importlib.util.module_from_spec(spec); assert spec and spec.loader
spec.loader.exec_module(mod)  # type: ignore[arg-type]
print('Adapter imported OK. Class present:', hasattr(mod, 'TraeCoderAgent'))

