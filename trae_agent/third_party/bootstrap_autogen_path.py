"""Bootstrap sys.path to locate vendored AutoGen source if available.

Order of precedence (first existing path wins):
1) third_party/autogen/python/packages (recommended: Git submodule)
2) autogen/python/packages (local sibling source)

Enable explicitly by setting VENDORED_AUTOGEN=1 (default: on). Set to "0" to disable.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def _maybe_add(path: Path) -> bool:
    if path.exists():
        sp = str(path)
        if sp not in sys.path:
            sys.path.insert(0, sp)
        return True
    return False


def bootstrap() -> None:
    if os.getenv("VENDORED_AUTOGEN", "1") != "1":
        return

    here = Path(__file__).resolve()
    # Try a few parent levels to be resilient to minor layout changes
    for p in [here.parent, *here.parents]:
        # repo root candidates: look for directories at each level
        third_party = p / "third_party" / "autogen" / "python" / "packages"
        if _maybe_add(third_party):
            return
        sibling = p / "autogen" / "python" / "packages"
        if _maybe_add(sibling):
            return


# Eager bootstrap on import
bootstrap()

