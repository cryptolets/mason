"""
Claude Code with a subscription auth token.
"""
import json
from pathlib import Path
from typing import Optional

from mason.agents.cli.base import Cli
from mason.const import SANDBOX_BIN, SECRETS_DIR
from mason.exceptions import LoginError
from mason.models.agent import Agent
from mason.models.results import Tokens


class Claude(Cli):
    name = "claude"
    hosts = ["api.anthropic.com", "platform.claude.com"]
    auth_token_name = "CLAUDE_CODE_OAUTH_TOKEN"

    def __init__(self, tmp: Optional[Path] = None, end: Optional[float] = None):
        super().__init__()
        path = SECRETS_DIR / "claude.token"
        self.auth_token = path.read_text().strip() if path.is_file() else ""
        if not self.auth_token:
            raise LoginError(f"{self.name}: {self.auth_error}")

    def command(self, agent: Agent, prompt: str) -> list[str]:
        return [
            str(SANDBOX_BIN / self.name),
            "-p", prompt,  # Run one prompt without the interactive UI.
            "--model", agent.model,  # Use the trial model.
            "--effort", agent.effort,  # Set reasoning effort.
            "--output-format", "stream-json",  # Stream events for the transcript.
            "--verbose",  # Claude requires this for streaming in print mode.
            "--dangerously-skip-permissions",  # Bubblewrap enforces the trial limits.
            "--tools", "Bash,Read,Edit,Write,Glob,Grep",  # Exclude web tools and subagents.
        ]

    def env(self, seconds: float) -> dict[str, str]:
        # By default, Claude stops waiting for a command before synthesis can finish.
        timeout = str(int(seconds * 1000))
        return {
            self.auth_token_name: self.auth_token,
            "BASH_DEFAULT_TIMEOUT_MS": timeout,
            "BASH_MAX_TIMEOUT_MS": timeout,
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        }

    def redact(self, text: str) -> str:
        return text.replace(self.auth_token, "[REDACTED]")

    def tokens(self, transcript: Path) -> Tokens:
        usage = None
        with transcript.open() as f:
            for line in f:
                event = json.loads(line)
                if event["type"] == "result":
                    usage = event["usage"]

        # Only the final event has exact counts. A stopped session does not send it.
        if usage is None:
            return Tokens()

        read, write = usage["cache_read_input_tokens"], usage["cache_creation_input_tokens"]
        total_input = usage["input_tokens"] + read + write
        output = usage["output_tokens"]
        return Tokens(
            input=total_input, cache_read=read, cache_write=write, output=output,
            reasoning=usage.get("output_tokens_details", {}).get("thinking_tokens"),
            total=total_input + output,
        )
