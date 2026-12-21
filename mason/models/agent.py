"""
Agents: one CLI session, or a sequence of roles that use the same CLI, model and effort.
"""
from pathlib import Path
from typing import Literal, Optional

from pydantic import Field, model_validator
from typing_extensions import Annotated

from mason.const import AGENTS_FILE, DEFAULT_PROMPT, FINISH, ROOT_DIR
from mason.models.task import Strict, read_yaml


class Role(Strict):
    """
    One session in a role sequence. next lists the roles that can follow, or finish.
    """
    name: str
    prompt: Path  # Mason-relative Markdown file
    next: Annotated[list[str], Field(min_length=1)] = [FINISH]


class Agent(Strict):
    """
    All sessions of a trial share its workspace and deadline.
    """
    cli: Literal["claude", "codex", "scripted"]
    model: Optional[str] = None
    effort: Optional[str] = None
    prompt: Optional[Path] = None  # single session only
    roles: list[Role] = []

    @model_validator(mode="after")
    def check(self):
        if self.cli != "scripted" and not self.model:
            raise ValueError(f"cli {self.cli} needs a model")
        if not self.roles:
            return self
        if self.prompt is not None:
            raise ValueError("set prompt on each role, not on an agent with roles")

        names = [r.name for r in self.roles]
        if len(set(names)) != len(names) or FINISH in names:
            raise ValueError(f"role names must be unique and not {FINISH!r}")
        for role in self.roles:
            unknown = set(role.next) - set(names) - {FINISH}
            if unknown:
                raise ValueError(f"role {role.name}: next names unknown roles: {', '.join(sorted(unknown))}")
        return self


def load_agents(path: Path = AGENTS_FILE) -> dict[str, Agent]:
    """
    Load every agent. Their prompt files must exist.
    """
    agents = {name: Agent.model_validate(entry) for name, entry in read_yaml(path).items()}

    for name, agent in agents.items():
        if not isinstance(name, str) or not name or Path(name).name != name or name == "..":
            raise ValueError(f"Invalid agent name {name!r}")

        prompts = [r.prompt for r in agent.roles] or [agent.prompt or DEFAULT_PROMPT]
        missing = [str(p) for p in prompts if not (ROOT_DIR / p).is_file()]
        if missing:
            raise ValueError(f"agent {name}: missing files: {', '.join(missing)}")
    return agents
