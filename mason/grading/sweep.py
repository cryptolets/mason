"""
Check the agent's sweep and write the full sweep for Tessera.
"""
from pathlib import Path
from typing import Optional

import yaml

from mason.const import SWEEP_FILE
from mason.helpers import kernel_file
from mason.models.access import Access
from mason.models.base import read_yaml
from mason.models.sweep import AgentSweep
from mason.models.task import Task


def check_sweep(task: Task, trial_dir: Path, access: Access) -> tuple[Optional[dict], list[str]]:
    """
    The live grader accepts sweep-only tasks.
    """
    if access.read_write != {Path(SWEEP_FILE)}:
        return None, ["Mason can only grade sweep.yaml"]

    path = trial_dir / "workspace" / SWEEP_FILE
    # The agent controls this file. A link can point to a private host file, and a pipe never ends.
    if path.is_symlink() or not path.is_file():
        return None, [f"{SWEEP_FILE} is missing or is not a regular file"]

    try:
        content = yaml.safe_load(path.read_text(errors="replace"))
        kernel = read_yaml(kernel_file(trial_dir, task.kernel))
        return prepare_sweep(task, kernel, content), []
    except (yaml.YAMLError, ValueError) as error:
        return None, [str(error)]


def prepare_sweep(task: Task, kernel: dict, content: dict, proposed: Optional[dict] = None) -> dict:
    """
    Check the proposal against the run inputs and expand the choices for Tessera.
    """
    additions = set()
    if proposed is not None:
        additions = check_kernel(kernel, proposed)
        kernel = proposed

    chosen = AgentSweep.model_validate(content)
    chosen.check(task, additions)

    sweep = {name: [value] for name, value in task.fixed_params.items()}
    sweep.update(chosen.sweep)
    for name, kind in kernel.get("params", {}).items():
        if kind == "width_map" and name in sweep:
            if "bitwidth" not in sweep:
                raise ValueError(f"Set bitwidth for {name}")
            sweep[name] = {width: sweep[name] for width in sweep["bitwidth"]}

    return {"sweep": sweep, "flags": {**task.fixed_flags, **chosen.flags}}


def check_kernel(original: dict, proposed: dict) -> set[str]:
    """
    Allow edits to parameter declarations and both keys. Return new parameter names.
    """
    editable = {"params", "design_key", "kernel_key"}
    protected = {k: v for k, v in original.items() if k not in editable}
    submitted = {k: v for k, v in proposed.items() if k not in editable}
    if yaml.safe_dump(protected) != yaml.safe_dump(submitted):
        raise ValueError("Only edit params, design_key and kernel_key in kernel.yaml")

    params = proposed.get("params", {})
    if not isinstance(params, dict):
        raise ValueError("Use a map for params")
    return params.keys() - original.get("params", {}).keys()


def write_full_sweep(chosen: dict, seed: int, dest: Path) -> None:
    """
    Add the private grading settings to the submission.
    """
    flags = {**chosen["flags"], "syn_sel": "all", "test_seed": seed}
    dest.write_text(yaml.safe_dump({**chosen, "flags": flags}, sort_keys=False))
