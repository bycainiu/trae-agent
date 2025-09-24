from __future__ import annotations

import asyncio
from pathlib import Path

from ..run_from_config import _amain


if __name__ == "__main__":
    # Adjust the path below to try round-robin or selector config
    cfg_path = Path(__file__).with_name("configs").joinpath("round_robin_three_agents.yaml")
    asyncio.run(_amain(str(cfg_path), task="Plan -> Code -> Review then TERMINATE"))

