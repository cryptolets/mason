"""
The agent CLIs that Mason can run. To add one, write a Cli class in its own file and list it here.
"""
from mason.agents.cli.base import Cli
from mason.agents.cli.claude import Claude

CLIS = {"claude": Claude}


def load_cli(name: str) -> Cli:
    if name not in CLIS:
        raise ValueError(f"Mason cannot run the {name} CLI yet")
    return CLIS[name]()
