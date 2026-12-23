"""
Coordinate independent trials with separate workspaces, sandboxes and deadlines.
"""
import logging
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from itertools import product
from pathlib import Path
from random import SystemRandom
from tempfile import TemporaryDirectory

import yaml

from mason.agents.agent import run_agent
from mason.agents.cli import Cli, load_cli
from mason.agents.proxy import proxy
from mason.const import FINISH, LOG_FORMAT, ROOT_DIR, SWEEP_FILE, TASK_COPY, TRIMMED_DIR
from mason.grading import grader, server
from mason.models.access import Access, resolve_access
from mason.models.agent import Agent, load_agents
from mason.models.results import TrialResult, append_result, total_tokens
from mason.models.task import Task, load_task
from mason.models.workflow import Workflow, load_workflow

logger = logging.getLogger('mason')


def run(task_file: Path, trials: int, jobs: int,
        threads: int, procs: int) -> str:
    """
    Queue the trials for each agent and workflow. Run up to jobs trials at once.
    Each Tessera call gets threads // jobs threads and procs unchanged. Return the run ID.
    """
    agents = load_agents()
    logger.debug("Loading task %s", task_file)
    task = load_task(task_file, set(agents))
    clis = {name: load_cli(agents[name].cli) for name in task.agents}
    workflows = {name: load_workflow(name) for name in task.workflows}

    # Keep each trial’s thread budget fixed as other trials finish.
    per_trial = threads // jobs
    if per_trial < procs:
        raise ValueError(f"{threads} threads for {jobs} jobs give each job {per_trial}, but one process needs {procs}")

    if not TRIMMED_DIR.is_dir():
        raise ValueError("Run 'mason trim' before starting a run")
    if resolve_access(task.kernel, task.file_access).read_write != {Path(SWEEP_FILE)}:
        raise ValueError(f"Mason can grade only tasks in which the agent edits {SWEEP_FILE}")

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    run_dir = ROOT_DIR / "runs" / run_id
    run_dir.mkdir(mode=0o700, parents=True)

    # All trials use the same private tests. Final verification uses a different seed.
    search, final = SystemRandom().sample(range(2**32), 2)
    config = {"task": task_file.stem, "search_seed": search, "final_seed": final}
    (run_dir / "config.yaml").write_text(yaml.safe_dump(config))

    # Agents read this copy, so a later edit of the task cannot change a run.
    shutil.copyfile(task_file, run_dir / TASK_COPY)

    log = logging.FileHandler(run_dir / "run.log")
    log.setFormatter(logging.Formatter(LOG_FORMAT))
    logger.addHandler(log)
    try:
        logger.info("Starting run %s", run_id)
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            pending = []
            for agent, workflow, trial in product(task.agents, task.workflows, range(1, trials + 1)):
                trial_dir = run_dir / agent / workflow / str(trial)
                trial_dir.mkdir(parents=True)
                pending.append(pool.submit(run_trial, trial_dir, task_file.stem, task, agents[agent],
                                           workflows[workflow], clis[agent], per_trial, procs))

            # Log each result as soon as it arrives, even if earlier trials are still running.
            for future in as_completed(pending):
                result = future.result()
                append_result(run_dir, result)
                logger.info("%s: %s", result.trial_id, result.outcome)
    finally:
        logger.removeHandler(log)
        log.close()

    return run_id


def run_trial(trial_dir: Path, task_name: str, task: Task, agent: Agent, workflow: Workflow, cli: Cli,
              threads: int, procs: int) -> TrialResult:
    """
    Run one agent in runs/<run_id>/<agent>/<workflow>/<trial>/ and verify its best submission.
    """
    start = time.time()
    end = start + task.deadline * 60
    run_id, agent_name, workflow_name, trial = trial_dir.parts[-4:]
    trial_id = f"{agent_name}/{workflow_name}/{trial}"
    logger.info("Starting trial %s", trial_id)

    # The sandbox and grader must use the same file permissions.
    access = resolve_access(task.kernel, task.file_access)
    sessions = {}
    submissions = []
    winner = None
    outcome = "no_submission"

    try:
        prepare_workspace(trial_dir, task, access)

        # Linux limits socket paths to 108 bytes. A trial path can be longer.
        tmp = TemporaryDirectory(prefix="mason-")
        sockets = Path(tmp.name)
        network = proxy(sockets, cli.hosts, trial_id)
        grading = server.serve(sockets, trial_dir, task, end, threads, procs)

        with tmp, network, grading as submissions:
            role = next(iter(workflow))
            while time.time() < end:
                session = run_agent(agent, role, workflow[role], cli, trial_dir, sockets, access, end)
                # A workflow can revisit a role. Keep each visit's token counts.
                sessions[f"{len(sessions) + 1}-{role}"] = session.tokens

                if session.interrupted:
                    outcome = "interrupted"
                    break

                # The agent only chooses when the workflow branches.
                choices = workflow[role]
                choice = choices[0] if len(choices) == 1 else session.next_role
                if choice not in choices:
                    logger.warning("Trial %s stopped after an invalid role choice", trial_id)
                    outcome = "interrupted"
                    break
                if choice == FINISH:
                    break
                role = choice

        # Let grading finish before ranking. Final verification has no search deadline.
        if submissions and outcome != "interrupted":
            winner = grader.select(task, submissions, trial_dir)
            outcome = grader.verify(task, winner, trial_dir, threads, procs) if winner else "failed"
    except OSError:
        logger.warning("Trial %s stopped after an I/O error", trial_id)
        outcome = "interrupted"
    finally:
        if (trial_dir / "tmp").is_dir():
            shutil.rmtree(trial_dir / "tmp")

    result = TrialResult(
        run_id=run_id, trial_id=trial_id, task=task_name, agent=agent_name,
        workflow=workflow_name, trial=int(trial), outcome=outcome,
        winner=winner, submissions=len(submissions), minutes=(time.time() - start) / 60,
        sessions=sessions, tokens=total_tokens(sessions),
    )
    (trial_dir / "summary.json").write_text(result.model_dump_json(indent=2))
    return result


def prepare_workspace(trial_dir: Path, task: Task, access: Access) -> None:
    """
    Create the directories that all sessions in this trial share.

    runs/<run_id>/<agent>/<workflow>/<trial>/
    ├── workspace/   Files that the agent writes
    ├── home/        Private home directory for the agent CLI
    └── tmp/         Scratch files that Mason deletes after the trial
    """
    workspace = trial_dir / "workspace"
    workspace.mkdir()
    (trial_dir / "home").mkdir()

    for path in access.read_write:
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("Workspace paths must stay inside the trial")
        # Keep the existing solution out of implementation trials.
        dest = workspace / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.touch()
    (trial_dir / "tmp").mkdir()


def resume(run_id: str) -> None:
    """
    Continue a paused run. Keep completed trials; restart interrupted ones from scratch.
    """
    raise NotImplementedError
