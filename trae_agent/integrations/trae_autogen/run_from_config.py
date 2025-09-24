from __future__ import annotations
# Optional bootstrap: when running from source tree with vendored AutoGen, add packages/*/src to sys.path
import os as _os, sys as _sys
if _os.getenv("VENDORED_AUTOGEN", "1") == "1":
    try:
        import pathlib as _pl
        _here = _pl.Path(__file__).resolve()
        _added = False
        for _p in [_here.parent, *_here.parents]:
            for _base in (
                _p / "trae-agent" / "third_party" / "autogen",
                _p / "third_party" / "autogen",
                _p / "autogen",
            ):
                _pkg_root = _base / "python" / "packages"
                if _pkg_root.exists():
                    for _child in _pkg_root.iterdir():
                        _src = _child / "src"
                        if _src.exists():
                            _sys.path.insert(0, str(_src))
                    _added = True
                    break
            if _added:
                break
        # Shim package metadata version() when running from source (no dist-info)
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
    except Exception:
        pass


import argparse
import asyncio

from typing import Optional

from .factory import build_agents_and_team, load_multi_agent_config


async def _amain(config_path: str, task: Optional[str]) -> None:
    # Resolve config absolute path and temporarily chdir to its directory
    _cfg_abs = _os.path.abspath(config_path)
    _cfg_dir = _os.path.dirname(_cfg_abs)
    _prev = _os.getcwd()
    try:
        _os.chdir(_cfg_dir)
        cfg = load_multi_agent_config(_cfg_abs)
        team, _agents = build_agents_and_team(cfg)
    finally:
        _os.chdir(_prev)

    # If task is not provided, use a simple placeholder to validate the pipeline
    run_task = task or "Say hello and then TERMINATE"

    # Run with a minimal console if available; otherwise, just drain the stream
    try:
        from autogen_agentchat.ui import Console

        await Console(team.run_stream(task=run_task))
        print("[run_from_config] Team run completed.")
    except Exception:
        # Fallback: consume the stream to completion without UI
        _last = None
        async for _evt in team.run_stream(task=run_task):
            _last = _evt
        print("[run_from_config] Team run completed (no UI).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run TraeChat multi-agent team from YAML/JSON config")
    parser.add_argument("config", type=str, help="Path to team config (YAML/JSON)")
    parser.add_argument("--task", type=str, default=None, help="Initial task instruction")
    args = parser.parse_args()

    asyncio.run(_amain(args.config, args.task))


if __name__ == "__main__":  # pragma: no cover
    main()

