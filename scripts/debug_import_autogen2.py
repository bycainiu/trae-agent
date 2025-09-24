import sys, pathlib, importlib
p = pathlib.Path('tests/integration/test_trae_autogen_adapter.py').resolve()
added = False
for parent in [p.parent, *p.parents]:
    for base in (parent / 'third_party' / 'autogen', parent / 'autogen'):
        pkg_root = base / 'python' / 'packages'
        if pkg_root.exists():
            paths = []
            for child in pkg_root.iterdir():
                src = child / 'src'
                if src.exists():
                    sys.path.insert(0, str(src))
                    paths.append(str(src))
            print('Inserted src paths:', paths)
            added = True
            break
    if added:
        break
print('Added:', added)
# Shim importlib.metadata.version for source checkouts without dist-info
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
try:
    import autogen_agentchat
    print('autogen_agentchat OK:', autogen_agentchat.__file__)
    import autogen_core
    print('autogen_core OK:', autogen_core.__file__)
    from autogen_agentchat.teams import RoundRobinGroupChat
    print('RoundRobinGroupChat imported OK:', RoundRobinGroupChat)
except Exception as e:
    import traceback; traceback.print_exc()
    print('IMPORT FAIL:', type(e).__name__, e)

