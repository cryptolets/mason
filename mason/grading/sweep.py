"""
Check the agent's sweep and write the full sweep for Tessera.
"""
from pathlib import Path
from typing import Optional

import yaml
from pydantic import ValidationError

from mason.const import SWEEP_FILE, WIDTH_PARAMS
from mason.models.sweep import AgentSweep
from mason.models.task import Task


def check_sweep(task: Task, trial_dir: Path) -> tuple[Optional[AgentSweep], list[str]]:
    """
    Read the agent's sweep and check it against the task.
    Return the sweep, or None and the violations.
    """
    path = trial_dir / "workspace" / SWEEP_FILE

    # The agent controls this file. A link can point to a private host file, and a pipe never ends.
    if path.is_symlink() or not path.is_file():
        return None, [f"{SWEEP_FILE} is missing or is not a regular file"]

    try:
        content = yaml.safe_load(path.read_text(errors="replace"))
        return AgentSweep.model_validate(content, context=task), []
    except (yaml.YAMLError, ValidationError) as error:
        return None, [str(error)]


def write_full_sweep(task: Task, chosen: AgentSweep, seed: int, dest: Path) -> None:
    """
    Write the sweep that Tessera runs: the agent's settings, the fixed settings and the private seed.
    """
    sweep = {name: [value] for name, value in task.fixed_params.items()}
    sweep.update(chosen.sweep)

    # Tessera wants these values for each bitwidth.
    for name in WIDTH_PARAMS & set(sweep):
        sweep[name] = {width: sweep[name] for width in sweep["bitwidth"]}

    flags = {**task.fixed_flags, **chosen.flags, "syn_sel": "all", "test_seed": seed}
    dest.write_text(yaml.safe_dump({"sweep": sweep, "flags": flags}, sort_keys=False))
