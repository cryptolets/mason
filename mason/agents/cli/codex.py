"""
Codex with a ChatGPT subscription.
"""
import base64
import fcntl
import json
import os
import subprocess
from pathlib import Path
from typing import Optional

from mason.agents.cli.base import Cli
from mason.const import SANDBOX_BIN, SANDBOX_HOME, SECRETS_DIR
from mason.exceptions import LoginError
from mason.models.agent import Agent
from mason.models.results import Tokens

HOME = SANDBOX_HOME / ".codex"


class Codex(Cli):
    name = "codex"
    hosts = ["chatgpt.com"]

    def __init__(self, tmp: Optional[Path] = None, end: Optional[float] = None):
        super().__init__()
        # Standalone Codex installs its tool host beside the main executable.
        for name in ("codex-code-mode-host", "codex-exec-server"):
            helper = self.program.with_name(name)
            if helper.is_file():
                self.programs[helper] = name

        auth = self.credentials(SECRETS_DIR / "codex", end)
        tokens = auth["tokens"]
        # Only the host can renew the login. Codex expects this field in trial copies.
        tokens["refresh_token"] = "unavailable"
        self.secrets = {tokens[key] for key in ("access_token", "id_token", "account_id") if tokens.get(key)}

        if tmp is not None:
            home = tmp / "codex"
            home.mkdir(mode=0o700)
            path = home / "auth.json"
            path.write_text(json.dumps(auth))
            path.chmod(0o600)
            self.mounts = {home: HOME}

    @staticmethod
    def refresh(home: Path) -> None:
        """
        Ask Codex to renew Mason's login and save it on the host.
        """
        messages = [
            {"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "mason", "version": "1"}}},
            {"method": "initialized"},
            {"id": 2, "method": "account/read", "params": {"refreshToken": True}},
        ]
        command = ["timeout", "45", "codex", "app-server", "-c", 'cli_auth_credentials_store="file"']
        env = dict(os.environ, CODEX_HOME=str(home))
        with subprocess.Popen(command, cwd=home, env=env, text=True, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
            # Keep stdin open until Codex finishes saving the new credentials.
            process.stdin.writelines(json.dumps(message) + "\n" for message in messages)
            process.stdin.flush()
            for line in process.stdout:
                if json.loads(line).get("id") == 2:
                    break

    @classmethod
    def read_login(cls, path: Path) -> tuple[dict, int]:
        """
        Read the host login and the expiration time in its access token.
        """
        auth = json.loads(path.read_text())
        tokens = auth.get("tokens") or {}
        if auth.get("OPENAI_API_KEY") or not tokens.get("access_token"):
            raise LoginError(f"{cls.name}: {cls.auth_error}")

        payload = tokens["access_token"].split(".")[1]
        expiry = json.loads(base64.urlsafe_b64decode(payload + "==="))["exp"]
        return auth, expiry

    @classmethod
    def credentials(cls, home: Path, end: Optional[float]) -> dict:
        """
        Renew the host login only if it cannot cover the trial and Codex's five-minute buffer.
        """
        path = home / "auth.json"
        if not path.is_file():
            raise LoginError(f"{cls.name}: {cls.auth_error}")

        # Codex replaces auth.json during refresh. Lock a separate file across Mason runs.
        with (home / "mason.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            auth, expiry = cls.read_login(path)
            if end is None or expiry > end + 300:
                return auth

            cls.refresh(home)
            auth, expiry = cls.read_login(path)
            if expiry <= end + 300:
                raise LoginError("Codex login expires too soon. Sign in again or shorten the trial.")
            return auth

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
