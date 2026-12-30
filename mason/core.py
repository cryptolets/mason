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

from mason.agents.agent import dispatch_prompt, run_agent
from mason.agents.cli import load_cli
from mason.agents.proxy import proxy
from mason.const import (AGENTS_FILE, FINISH, INPUT_DIRS, INPUTS, LOG_FORMAT,
                         ROOT_DIR, RUNS_DIR, TASK_COPY, TRIMMED_DIR)
from mason.exceptions import DispatchError, LoginError
from mason.grading import grader, server
from mason.grading.tessera import new_kernel
from mason.helpers import inputs_dir, kernel_path, set_aside
from mason.models.access import Access, resolve_access
from mason.models.agent import Agent, load_agents
from mason.models.results import Tokens, TrialResult, append_result, load_summary, save_summary, total_tokens
from mason.models.task import Task, load_task
from mason.models.workflow import ParallelStep, Workflow, load_dispatch, load_workflow

logger = logging.getLogger('mason')


def load_run(root: Path, task_file: Path) -> tuple[Task, dict[str, Agent], dict[str, Workflow]]:
    """
    Load a task with its agents, workflows and CLIs. root is Mason or the inputs of a run.
    """
    agents = load_agents(root)
    logger.debug("Loading task %s", task_file)
    task = load_task(root, task_file, set(agents))
    workflows = {name: load_workflow(root, name) for name in task.workflows}

    for name in task.agents:
        load_cli(agents[name].cli)

    return task, agents, workflows


def setup_run(task_file: Path, trials: int, jobs: int, threads: int, procs: int) -> Path:
    """
    Create the folder of a new run with its inputs and settings.
    """
    load_run(ROOT_DIR, task_file)  # find mistakes before the run folder exists

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    run_dir = RUNS_DIR / run_id
    run_dir.mkdir(mode=0o700, parents=True)

    # Trials and resume read only these copies, so a later edit cannot change a run.
    inputs = run_dir / INPUTS
    for name in INPUT_DIRS:
        shutil.copytree(ROOT_DIR / name, inputs / name, ignore=shutil.ignore_patterns("vendor"))
    shutil.copyfile(ROOT_DIR / AGENTS_FILE, inputs / AGENTS_FILE)
    shutil.copyfile(task_file, run_dir / TASK_COPY)

    # All trials use the same private tests. Final verification uses a different seed.
    search, final = SystemRandom().sample(range(2**32), 2)
    config = {"task": task_file.stem, "search_seed": search, "final_seed": final,
              "trials": trials, "jobs": jobs, "threads": threads, "procs": procs}
    (run_dir / "config.yaml").write_text(yaml.safe_dump(config))
    return run_dir


def prepare_workspace(trial_dir: Path, task: Task, access: Access) -> None:
    """
    Create the workspace for the sequential roles in this trial.

    runs/<run_id>/<agent>/<workflow>/<trial>/
    ├── workspace/   Files that the agent writes
    ├── outputs/     Files that sessions share with later steps
    ├── feedback/    Read-only details of each submission
    ├── home/        Private home directory for the agent CLI
    └── tmp/         Scratch files that Mason deletes after the trial
    """
    workspace = trial_dir / "workspace"
    workspace.mkdir()
    (trial_dir / "home").mkdir()
    (trial_dir / "feedback").mkdir()
    (trial_dir / "outputs").mkdir()

    kernel = kernel_path(task.kernel)
    existing_paths = access.sources.keys() if task.implementation == "existing" else set()
    for path in access.read_write | existing_paths:
        dest = workspace / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        if path == kernel / "kernel.yaml" or path in existing_paths:
            shutil.copyfile(access.sources[path], dest)
        elif path == task.main_header:
            starter = new_kernel(trial_dir, task.kernel)
            shutil.copyfile(starter / "impl" / path.name, dest)
        else:
            dest.touch()

    (trial_dir / "tmp").mkdir()


def prepare_worker_workspace(trial_dir: Path, session_dir: Path) -> None:
    """
    Give one worker a private copy of the current workspace and empty home and tmp directories.
    """
    session_dir.mkdir()
    shutil.copytree(trial_dir / "workspace", session_dir / "workspace", symlinks=True)
    (session_dir / "home").mkdir()
    (session_dir / "tmp").mkdir()


def run_parallel(step: ParallelStep, trial_dir: Path, sockets: Path, access: Access,
                 agent: Agent, deadline: float, sessions: dict[str, Tokens]) -> None:
    """
    Run one worker per instruction in a private copy of the trial workspace.
    Share successful workers' outputs with later steps only after all workers stop.
    """
    outputs = trial_dir / "outputs"
    instructions = step.instructions
    if instructions is None:
        instructions = load_dispatch(outputs / next(reversed(sessions)), step.max_agents)
    start = len(sessions)

    with TemporaryDirectory(prefix="parallel-", dir=trial_dir) as tmp:
        stage = Path(tmp) / "outputs"
        stage.mkdir()
        pending = []
        with ThreadPoolExecutor(max_workers=len(instructions)) as pool:
            for position, instruction in enumerate(instructions, 1):
                if time.time() >= deadline:
                    break

                session_dir = Path(tmp) / str(position)
                prepare_worker_workspace(trial_dir, session_dir)

                cli = load_cli(agent.cli, session_dir, deadline)
                prompt = f"\nWorker {position} of {len(instructions)}.\n{instruction}\n"
                pending.append(pool.submit(
                    run_agent, agent, step.parallel, [], cli, trial_dir, sockets, access, deadline,
                    number=start + position, outputs_dir=stage, submit=False,
                    session_dir=session_dir, instructions=prompt,
                ))

        completed = False
        for position, future in enumerate(pending, 1):
            key = f"{start + position}-{step.parallel}"
            try:
                session = future.result()
            except Exception as error:
                logger.warning("Session %s failed with %s", key, type(error).__name__)
                sessions[key] = Tokens()
                continue
            if session is None:
                continue
            sessions[key] = session.tokens
            if not session.interrupted:
                completed = True

        # Publish only after every worker exits so siblings cannot see these files.
        for output in stage.iterdir():
            output.rename(outputs / output.name)

        if not completed and time.time() < deadline:
            raise DispatchError("All parallel sessions failed.")


def verify_trial(trial_dir: Path, task: Task, result: TrialResult, threads: int, procs: int) -> TrialResult:
    """
    Verify the winner of a trial and save the final outcome. This step has no deadline.
    """
    start = time.time()
    if (trial_dir / "final").exists():
        set_aside(trial_dir / "final")

    try:
        result.outcome = grader.verify(task, result.winner, trial_dir, threads, procs)
    except OSError:
        logger.warning("Verification of %s stopped after an I/O error", result.trial_id)

    result.minutes += (time.time() - start) / 60
    save_summary(trial_dir, result)
    return result


def run_trial(trial_dir: Path, task_name: str, task: Task, agent: Agent, workflow: Workflow,
              threads: int, procs: int) -> TrialResult:
    """
    Run the workflow's sequential and parallel sessions under one trial deadline.
    After grading finishes, verify the best submission outside that deadline.
    """
    start = time.time()
    end = start + task.deadline * 60
    run_id, agent_name, workflow_name, trial = trial_dir.parts[-4:]
    trial_id = f"{agent_name}/{workflow_name}/{trial}"
    logger.info("Starting trial %s", trial_id)

    access = resolve_access(inputs_dir(trial_dir), task.kernel, task.file_access)
    sessions: dict[str, Tokens] = {}
    submissions = []
    winner = None
    outcome = "no_submission"

    try:
        prepare_workspace(trial_dir, task, access)

        # Linux limits socket paths to 108 bytes. A trial path can be longer.
        with TemporaryDirectory(prefix="mason-") as tmp:
            cli = load_cli(agent.cli, Path(tmp), end)
            sockets = Path(tmp) / "sockets"
            sockets.mkdir()
            network = proxy(sockets, cli.hosts, trial_id)
            grading = server.serve(sockets, trial_dir, task, access, end, threads, procs)

            with network, grading as submissions:
                role = next(iter(workflow))
                while role != FINISH and time.time() < end:
                    step = workflow[role]
                    if isinstance(step, ParallelStep):
                        run_parallel(step, trial_dir, sockets, access, agent, end, sessions)
                        role = step.next[0]
                    else:
                        number = len(sessions) + 1
                        session = run_agent(
                            agent, role, step.next, cli, trial_dir, sockets, access, end,
                            number=number, outputs_dir=trial_dir / "outputs",
                            submit=step.submit, instructions=dispatch_prompt(workflow, step.next),
                        )
                        if session is None:
                            break
                        sessions[f"{number}-{role}"] = session.tokens

                        if session.interrupted:
                            outcome = "interrupted"
                            break
                        if time.time() >= end:
                            break

                        # The agent only chooses when the workflow branches.
                        choice = step.next[0] if len(step.next) == 1 else session.next_role
                        if choice not in step.next:
                            logger.warning("Trial %s stopped after an invalid role choice", trial_id)
                            outcome = "interrupted"
                            break
                        role = choice

        # Let grading finish before ranking. A winner stays interrupted until verify_trial finishes.
        if submissions and outcome != "interrupted":
            winner = grader.select(task, submissions, trial_dir)
            outcome = "interrupted" if winner else "failed"
    except LoginError as error:
        logger.warning("Trial %s stopped during login. %s", trial_id, error)
        outcome = "interrupted"
    except DispatchError as error:
        logger.warning("Trial %s stopped. %s", trial_id, error)
        outcome = "interrupted"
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
    save_summary(trial_dir, result)
    return verify_trial(trial_dir, task, result, threads, procs) if winner else result


def run_trials(run_dir: Path) -> None:
    """
    Run each trial of a run that is not finished, up to jobs trials at once.
    """
    config = yaml.safe_load((run_dir / "config.yaml").read_text())
    task, agents, workflows = load_run(run_dir / INPUTS, run_dir / TASK_COPY)

    # Keep each trial's thread budget fixed as other trials finish.
    budget = config["threads"] // config["jobs"], config["procs"]

    log = logging.FileHandler(run_dir / "run.log")
    log.setFormatter(logging.Formatter(LOG_FORMAT))
    logger.addHandler(log)
    try:
        logger.info("Starting run %s", run_dir.name)
        (run_dir / "results.jsonl").write_text("")  # one row for each trial, also after resume

        with ThreadPoolExecutor(max_workers=config["jobs"]) as pool:
            pending = []
            for agent, workflow, trial in product(task.agents, task.workflows, range(1, config["trials"] + 1)):
                trial_dir = run_dir / agent / workflow / str(trial)
                result = load_summary(trial_dir)

                if result and result.outcome != "interrupted":
                    append_result(run_dir, result)
                elif result and result.winner:
                    pending.append(pool.submit(verify_trial, trial_dir, task, result, *budget))
                else:
                    if trial_dir.exists():
                        set_aside(trial_dir)
                    trial_dir.mkdir(parents=True)
                    pending.append(pool.submit(run_trial, trial_dir, config["task"], task, agents[agent],
                                               workflows[workflow], *budget))

            # Log each result as soon as it arrives, even if earlier trials are still running.
            for future in as_completed(pending):
                result = future.result()
                append_result(run_dir, result)
                logger.info("%s: %s", result.trial_id, result.outcome)
    finally:
        logger.removeHandler(log)
        log.close()


def run(task_file: Path, trials: int, jobs: int,
        threads: int, procs: int) -> str:
    """
    Run each agent with each workflow for the given number of trials. Return the run ID.
    """
    if threads // jobs < procs:
        raise ValueError(f"{threads} threads for {jobs} jobs give each job {threads // jobs}, "
                         f"but one process needs {procs}")
    if not TRIMMED_DIR.is_dir():
        raise ValueError("Run 'mason trim' before starting a run")

    run_dir = setup_run(task_file, trials, jobs, threads, procs)
    run_trials(run_dir)
    return run_dir.name


def resume(run_id: str) -> None:
    """
    Continue a stopped run. Keep finished trials and restart the others from scratch.
    If only the verification of a trial is missing, run only that.
    """
    run_dir = RUNS_DIR / run_id
    if not run_dir.is_dir():
        raise ValueError(f"unknown run: {run_id}")
    run_trials(run_dir)
