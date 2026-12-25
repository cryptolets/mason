"""
Run an agent in the trial sandbox with the user's subscription login.
"""
import logging
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from mason.agents.cli import Cli
from mason.agents.sandbox import SANDBOX_ENV, trial_argv
from mason.const import NEXT_ROLE_FILE, SANDBOX_WORK
from mason.helpers import inputs_dir
from mason.models.agent import Agent
from mason.models.results import AgentResult
from mason.models.access import Access

logger = logging.getLogger('mason')


def build_prompt(root: Path, role: str, choices: list[str], minutes: int) -> str:
    """
    Read the prompt of the role and add the time left.
    If more than one role can follow, ask the agent to select one.
    """
    prompt = (root / "prompts" / f"{role}.md").read_text()
    prompt += f"\nYou have {minutes} minutes left.\n"

    if len(choices) > 1:
        prompt += (f"\nBefore you stop, write only one of these words to {SANDBOX_WORK / NEXT_ROLE_FILE}: "
                   f"{', '.join(choices)}.\n")
    return prompt


def run_agent(agent: Agent, role: str, choices: list[str], cli: Cli, trial_dir: Path, sockets: Path,
              access: Access, deadline: float) -> AgentResult:
    """
    Run one role as one session in the sandbox and save its transcript.
    Stop it when it ends or at deadline, the trial end time in Unix seconds.
    """
    transcripts = trial_dir / "transcripts"
    transcripts.mkdir(exist_ok=True)
    transcript = transcripts / f"{len(list(transcripts.iterdir())) + 1}-{role}.jsonl"

    next_file = trial_dir / "workspace" / NEXT_ROLE_FILE
    next_file.unlink(missing_ok=True)

    seconds = max(0, deadline - time.time())
    prompt = build_prompt(inputs_dir(trial_dir), role, choices, int(seconds // 60))
    argv = trial_argv(access, trial_dir, sockets, cli, cli.command(agent, prompt))
    env = {**SANDBOX_ENV, **cli.env(seconds)}

    out = transcript.open("w", buffering=1)  # save each line immediately
    errors = tempfile.TemporaryFile("w+", errors="replace")
    process = subprocess.Popen(
        argv, env=env, text=True, errors="replace",
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors,
    )
    timer = threading.Timer(seconds, process.kill)

    with out, errors, process:
        timer.start()
        for line in process.stdout:
            # The deadline can cut the last JSON event in half.
            if line.endswith("\n"):
                out.write(cli.redact(line))
        process.wait()
        timer.cancel()

        interrupted = process.returncode != 0 and time.time() < deadline
        if interrupted:
            errors.seek(0)
            message = cli.redact(errors.read())[-500:]
            logger.warning("Session %s stopped with exit code %d. See %s. %s",
                           role, process.returncode, transcript, message)

    # The agent controls this file, so do not follow a link to a host file.
    next_role = None
    if next_file.is_file() and not next_file.is_symlink():
        next_role = next_file.read_text(errors="replace").strip()

    return AgentResult(cli.tokens(transcript), next_role, interrupted)
