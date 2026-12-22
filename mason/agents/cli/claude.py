"""
Claude Code with a subscription auth token.
"""
import json
from pathlib import Path

from mason.agents.cli.base import Cli
from mason.const import SANDBOX_BIN
from mason.models.agent import Agent
from mason.models.results import Tokens


class Claude(Cli):
    name = "claude"
    hosts = ["api.anthropic.com", "platform.claude.com"]
    auth_token_name = "CLAUDE_CODE_OAUTH_TOKEN"

    def command(self, agent: Agent, prompt: str) -> list[str]:
        return [
            str(SANDBOX_BIN / self.name), "-p", prompt,
            "--model", agent.model,
            "--effort", agent.effort,
            "--output-format", "stream-json", "--verbose",
            "--dangerously-skip-permissions",  # the sandbox sets the limits
            "--tools", "Bash,Read,Edit,Write,Glob,Grep",  # no web tools or subagents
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

    def tokens(self, transcript: Path) -> Tokens:
        usage = None
        with transcript.open() as f:
            for line in f:
                # The deadline can cut the last line.
                if line.endswith("}\n"):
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
