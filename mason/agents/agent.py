"""
Run an agent in the trial sandbox with the user's subscription login.
"""
import logging
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Optional

from mason.agents.cli import Cli
from mason.agents.sandbox import SANDBOX_ENV, trial_command
from mason.const import DISPATCH_FILE, NEXT_ROLE_FILE, SANDBOX_OUTPUT, SANDBOX_OUTPUTS, SANDBOX_WORK
from mason.helpers import inputs_dir, prompt_paths
from mason.models.agent import Agent
from mason.models.results import AgentResult
from mason.models.access import Access
from mason.models.workflow import ParallelStep, Workflow

logger = logging.getLogger('mason')


def dispatch_prompt(workflow: Workflow, choices: list[str]) -> str:
    """
    Tell the agent how to assign work if the next step needs its instructions.
    """
    prompt = ""
    for choice in choices:
        step = workflow.get(choice)
        if isinstance(step, ParallelStep) and step.max_agents is not None:
            command = f"If the next step is {choice}, write" if len(choices) > 1 else "Write"
            prompt += (
                f"\n{command} 1 to {step.max_agents} instructions "
                f"in {SANDBOX_OUTPUT / DISPATCH_FILE}.\nUse a YAML list of nonempty strings.\n"
            )
    return prompt


def build_prompt(root: Path, role: str, choices: list[str], minutes: int, *, submit: bool) -> str:
    """
    Read the prompt of the role and add the time left.
    If more than one role can follow, ask the agent to select one.
    """
    prompt = prompt_paths(root)[role].read_text()
    prompt += f"\nYou have {minutes} minutes left.\n"
    prompt += f"Write files for later roles in your private {SANDBOX_OUTPUT} directory.\n"
    prompt += f"Read files from earlier stages in {SANDBOX_OUTPUTS}/<session>.\n"
    prompt += "Your role can submit.\n" if submit else "Submission permission is off for your role.\n"

    if len(choices) > 1:
        prompt += (f"\nBefore you stop, write only one of these words to {SANDBOX_WORK / NEXT_ROLE_FILE}: "
                   f"{', '.join(choices)}.\n")
    return prompt


def run_agent(agent: Agent, role: str, choices: list[str], cli: Cli, trial_dir: Path, sockets: Path,
              access: Access, deadline: float, *, number: int, outputs_dir: Path, submit: bool,
              session_dir: Optional[Path] = None, instructions: str = "") -> Optional[AgentResult]:
    """
    Run one role as one session in the sandbox and save its transcript.
    Stop it when it ends or at deadline, the trial end time in Unix seconds.
    """
    seconds = deadline - time.time()
    if seconds <= 0:
        return None

    transcript = trial_dir / "transcripts" / f"{number}-{role}.jsonl"
    transcript.parent.mkdir(exist_ok=True)
    next_file = (session_dir or trial_dir) / "workspace" / NEXT_ROLE_FILE
    next_file.unlink(missing_ok=True)

    prompt = build_prompt(inputs_dir(trial_dir), role, choices, int(seconds // 60), submit=submit) + instructions
    env = {**SANDBOX_ENV, **cli.env(seconds)}

    with tempfile.TemporaryDirectory(dir=trial_dir) as tmp, \
         tempfile.TemporaryFile("w+", errors="replace") as errors:

        output = Path(tmp) / "output"
        output.mkdir()
        command = trial_command(access, trial_dir, sockets, cli, cli.command(agent, prompt),
                                output=output, session_dir=session_dir, submit=submit)
        if time.time() >= deadline:
            return None
        process = subprocess.Popen(
            command, env=env, text=True, errors="replace",
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors,
        )
        timer = threading.Timer(max(0, deadline - time.time()), process.kill)
        with process:
            timer.start()
            try:
                with transcript.open("w", buffering=1) as out:
                    for line in process.stdout:
                        # The deadline can cut the last JSON event in half.
                        if line.endswith("\n"):
                            out.write(cli.redact(line))
                process.wait()
            except BaseException:
                process.kill()
                raise
            finally:
                timer.cancel()

        interrupted = process.returncode != 0 and time.time() < deadline
        if interrupted:
            errors.seek(0)
            message = cli.redact(errors.read())[-500:]
            logger.warning("Session %s stopped with exit code %d. See %s. %s",
                           role, process.returncode, transcript, message)
        elif process.returncode == 0:
            output.rename(outputs_dir / transcript.stem)

    # The agent controls this file, so do not follow a link to a host file.
    next_role = None
    if (len(choices) > 1 and not interrupted and time.time() < deadline
            and not next_file.is_symlink() and next_file.is_file()):
        next_role = next_file.read_text(errors="replace").strip()

    return AgentResult(cli.tokens(transcript), next_role, interrupted)
