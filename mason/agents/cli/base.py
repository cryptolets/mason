"""
What Mason needs from every agent CLI.
"""
import shutil
from pathlib import Path

from mason.models.agent import Agent
from mason.models.results import Tokens


class LoginError(ValueError):
    """
    The agent cannot start with the current login.
    """


class Cli:
    """
    Check the CLI before a run. Each trial prepares its own writable mounts.
    """
    name: str
    hosts: list[str]
    auth_error = "The authentication token is missing or invalid."

    def __init__(self):
        """
        Find the CLI executable and set up its sandbox mounts.
        """
        program = shutil.which(self.name)
        if program is None:
            raise ValueError(f"Install the {self.name} CLI")

        self.program = Path(program).resolve()
        self.programs = {self.program: self.name}
        self.mounts: dict[Path, Path] = {}

    def command(self, agent: Agent, prompt: str) -> list[str]:
        """
        Build the command for one non-interactive session that prints JSON lines.
        """
        raise NotImplementedError

    def env(self, seconds: float) -> dict[str, str]:
        """
        Return the environment variables the CLI needs for this session.
        """
        raise NotImplementedError

    def redact(self, text: str) -> str:
        """
        Hide credentials before Mason saves the agent's output.
        """
        raise NotImplementedError

    def tokens(self, transcript: Path) -> Tokens:
        """
        Read the session's token counts from its transcript.
        """
        raise NotImplementedError
