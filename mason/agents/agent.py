"""
Run an agent in the trial sandbox with the user's subscription login.
"""
from pathlib import Path
from typing import NamedTuple, Optional

from mason.models.agent import Agent, Role
from mason.models.results import Tokens
from mason.models.task import Access


class AgentResult(NamedTuple):
    name: str  # role name, or the agent name for a single session
    transcript: Path  # JSONL without credentials or host paths
    tokens: Tokens
    next_role: Optional[str]  # the role or finish that the session selected
    exhausted: bool  # the subscription limit stopped the session


def run_agent(agent: Agent, role: Optional[Role], trial_dir: Path, access: Access,
              deadline: float) -> AgentResult:
    """
    Run one session without web search in the sandbox that trial_argv builds from access.
    Stop it when it ends or at deadline, the trial end time in Unix seconds.
    """
    raise NotImplementedError
