"""
Codex with a ChatGPT subscription.
"""
import json
import os
import shutil
from pathlib import Path
from typing import Optional

from mason.agents.cli.base import Cli
from mason.const import SANDBOX_BIN, SANDBOX_HOME, SECRETS_DIR
from mason.models.agent import Agent
from mason.models.results import Tokens

HOME = SANDBOX_HOME / ".codex"


class Codex(Cli):
    name = "codex"
    hosts = ["chatgpt.com", "auth.openai.com"]

    def __init__(self, tmp: Optional[Path] = None):
        super().__init__()
        # Standalone Codex installs its tool host beside the main executable.
        for name in ("codex-code-mode-host", "codex-exec-server"):
            helper = self.program.with_name(name)
            if helper.is_file():
                self.programs[helper] = name

        self.auth = SECRETS_DIR / "codex/auth.json"
        self.secrets = self.credentials(self.auth)
        if tmp is not None:
            home = tmp / "codex"
            home.mkdir(mode=0o700)
            shutil.copyfile(self.auth, home / "auth.json")
            self.auth = home / "auth.json"
            self.auth.chmod(0o600)
            self.mounts = {home: HOME}

    @classmethod
    def credentials(cls, path: Path) -> set[str]:
        """
        Read the ChatGPT login values that Mason must hide in transcripts.
        """
        # The trial can replace auth.json with a link or a pipe.
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd) as f:
            data = json.load(f)

        tokens = data.get("tokens") or {}
        if data.get("OPENAI_API_KEY") or not tokens.get("access_token"):
            raise ValueError(f"{cls.name}: {cls.auth_error}")

        return {value for value in tokens.values() if isinstance(value, str) and value}

    def command(self, agent: Agent, prompt: str) -> list[str]:
        return [
            str(SANDBOX_BIN / self.name),
            "exec",  # Run one prompt without the interactive UI.
            "--json",  # Stream events for the transcript.
            "--ephemeral",  # Skip saved Codex sessions.
            "--model", agent.model,  # Use the trial model.
            "--effort", agent.effort,  # Set reasoning effort.
            "--skip-git-repo-check",  # The workspace has no Git history.
            "--ignore-user-config",  # Keep personal settings out of trials.
            "--ignore-rules",  # Skip local command policy files.
            "--web-search", "disabled",  # Disable web search.
            "--no-subagents",  # Mason manages the workflow.
            "--no-read-memories",  # Keep prior sessions out of the prompt.
            "--disable", "apps",  # Disable connected apps.
            "--disable", "plugins",  # Disable plugin tools.
            "--disable", "hooks",  # Skip local hooks.
            "--dangerously-bypass-approvals-and-sandbox",  # Bubblewrap enforces the trial limits.
            "--", prompt,  # Treat leading dashes as prompt text.
        ]

    def env(self, seconds: float) -> dict[str, str]:
        return {"CODEX_HOME": str(HOME)}

    def redact(self, text: str) -> str:
        # Retain the old tokens too, since a transcript may quote either login.
        try:
            self.secrets.update(self.credentials(self.auth))
        except (OSError, ValueError):
            pass
        for secret in self.secrets:
            text = text.replace(secret, "[REDACTED]")
        return text

    def tokens(self, transcript: Path) -> Tokens:
        usage = None
        with transcript.open() as f:
            for line in f:
                event = json.loads(line)
                if event["type"] == "turn.completed" and event.get("usage"):
                    usage = event["usage"]

        if usage is None:
            return Tokens()

        inputs, outputs = usage["input_tokens"], usage["output_tokens"]
        return Tokens(
            input=inputs, output=outputs, total=inputs + outputs,
            cache_read=usage.get("cached_input_tokens"),
            cache_write=usage.get("cache_write_input_tokens"),
            reasoning=usage.get("reasoning_output_tokens"),
        )
