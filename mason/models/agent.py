"""
Agents: a CLI with a model and an effort.
"""
from pathlib import Path

from pydantic import Field

from mason.const import AGENTS_FILE
from mason.models.base import Strict, read_yaml


class Agent(Strict):
    """
    Every role of a trial uses the same agent.
    """
    cli: str
    model: str = Field(min_length=1)
    effort: str = Field(min_length=1)


def load_agents(root: Path) -> dict[str, Agent]:
    agents = {name: Agent.model_validate(entry) for name, entry in read_yaml(root / AGENTS_FILE).items()}

    # Each name is also a folder in runs/<run_id>/.
    for name in agents:
        if not isinstance(name, str) or not name or Path(name).name != name or name == "..":
            raise ValueError(f"Invalid agent name {name!r}")
    return agents
