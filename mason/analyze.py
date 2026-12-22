"""
Inspect a run: group trial results by task, agent and workflow.
"""
from typing import Literal, Optional


def analyze(run_id: str, stats: Optional[str], rows: Literal["group", "trial", "submission"],
            where: list[str], all_columns: bool, fmt: Literal["table", "csv", "json"]) -> str:
    """
    Show means, success counts, time and tokens. Hardware statistics use verified winners
    only. Interrupted trials appear apart.
    """
    raise NotImplementedError
