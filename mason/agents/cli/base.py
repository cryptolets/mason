"""
What Mason needs from every agent CLI.
"""
import shutil
from pathlib import Path

from mason.const import ENV_FILE
from mason.models.agent import Agent
from mason.models.results import Tokens


def read_auth_token(name: str) -> str:
    if ENV_FILE.is_file():
        for line in ENV_FILE.read_text().splitlines():
            key, _, value = line.partition("=")
            if key.strip() == name and value.strip():
                return value.strip()
    raise ValueError(f"Set {name} in .env")


class Cli:
    """
    What Mason needs to know about a CLI. Create it before a run to find a missing program or auth token.
    """
    name: str
    hosts: list[str]  # reachable through the proxy; the run log shows refused hosts
    auth_token_name: str  # variable in .env

    def __init__(self):
        program = shutil.which(self.name)
        if program is None:
            raise ValueError(f"Install the {self.name} CLI")

        self.program = Path(program).resolve()
        self.auth_token = read_auth_token(self.auth_token_name)

    def command(self, agent: Agent, prompt: str) -> list[str]:
        """
        Return the command that runs one session without questions and prints JSON lines.
        """
        raise NotImplementedError

    def env(self, seconds: float) -> dict[str, str]:
        """
        Return the variables for a session that can last the given number of seconds.
        """
        raise NotImplementedError

    def tokens(self, transcript: Path) -> Tokens:
        """
        Count the tokens of one session.
        """
        raise NotImplementedError
