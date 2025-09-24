import sys, pathlib
p = pathlib.Path('tests/integration/test_trae_autogen_adapter.py').resolve()
added = False
for parent in [p.parent, *p.parents]:
    for base in (parent / 'third_party' / 'autogen', parent / 'autogen'):
        pkg_root = base / 'python' / 'packages'
        if pkg_root.exists():
            for child in pkg_root.iterdir():
                src = child / 'src'
                if src.exists():
                    sys.path.insert(0, str(src))
            added = True
            break
    if added:
        break
print('Added:', added)
# metadata shim
import importlib.metadata as im
PNF = getattr(im, 'PackageNotFoundError', Exception)
_orig = im.version

def _ver(name: str) -> str:
    try:
        return _orig(name)
    except PNF:
        if name in {'autogen_agentchat','autogen_core','autogen_ext'}:
            return '0.0.0'
        raise
im.version = _ver
# opentelemetry stub
import types as t
if 'opentelemetry.trace' not in sys.modules:
    ot = t.ModuleType('opentelemetry')
    trace = t.ModuleType('opentelemetry.trace')
    class TracerProvider: pass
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
    trace.TracerProvider = TracerProvider
    trace.Span = Span
    trace.SpanKind = SpanKind
    trace.Status = Status
    trace.StatusCode = StatusCode
    trace.get_tracer = get_tracer
    trace.set_span_in_context = set_span_in_context
    ot.trace = trace
    sys.modules['opentelemetry'] = ot
    sys.modules['opentelemetry.trace'] = trace
print('TRACE STUB:', sys.modules.get('opentelemetry.trace'), dir(sys.modules.get('opentelemetry.trace'))[:8])
try:
    import autogen_agentchat
    print('agentchat:', autogen_agentchat.__file__)
    import autogen_core
    print('core:', autogen_core.__file__)
    from autogen_agentchat.teams import RoundRobinGroupChat
    print('RoundRobinGroupChat OK')
except Exception as e:
    import traceback; traceback.print_exc()
    print('IMPORT FAIL:', type(e).__name__, e)

