"""
The agent CLIs that Mason can run. To add one, write a Cli class in its own file and list it here.
"""
from pathlib import Path
from typing import Optional

from mason.agents.cli.base import Cli
from mason.agents.cli.claude import Claude
from mason.agents.cli.codex import Codex

CLIS = {"claude": Claude, "codex": Codex}


def load_cli(name: str, tmp: Optional[Path] = None, end: Optional[float] = None) -> Cli:
    if name not in CLIS:
        raise ValueError(f"Mason cannot run the {name} CLI yet")
    return CLIS[name](tmp, end)
