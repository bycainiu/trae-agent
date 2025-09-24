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
try:
    spec = importlib.util.find_spec('autogen_agentchat')
    print('find_spec autogen_agentchat:', bool(spec))
    import autogen_agentchat
    print('Imported autogen_agentchat from:', autogen_agentchat.__file__)
    spec2 = importlib.util.find_spec('autogen_core')
    print('find_spec autogen_core:', bool(spec2))
    import autogen_core
    print('Imported autogen_core from:', autogen_core.__file__)
except Exception as e:
    print('IMPORT FAIL:', type(e).__name__, e)

