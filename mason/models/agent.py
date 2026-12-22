"""
Agents: a CLI with a model and an effort.
"""
from pathlib import Path
from typing import Literal, Optional

from pydantic import model_validator

from mason.const import AGENTS_FILE
from mason.models.task import Strict, read_yaml


class Agent(Strict):
    """
    Every role of a trial uses the same agent.
    """
    cli: Literal["claude", "codex", "scripted"]
    model: Optional[str] = None
    effort: Optional[str] = None

    @model_validator(mode="after")
    def check(self):
        if self.cli != "scripted" and not (self.model and self.effort):
            raise ValueError(f"cli {self.cli} needs a model and an effort")
        return self


def load_agents(path: Path = AGENTS_FILE) -> dict[str, Agent]:
    agents = {name: Agent.model_validate(entry) for name, entry in read_yaml(path).items()}

    # Each name is also a folder in runs/<run_id>/.
    for name in agents:
        if not isinstance(name, str) or not name or Path(name).name != name or name == "..":
            raise ValueError(f"Invalid agent name {name!r}")
    return agents
