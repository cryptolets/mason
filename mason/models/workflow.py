"""
Workflows: the roles of a trial and the order in which they run.
"""
from pathlib import Path
from typing import Literal, Optional, Union

import yaml
from pydantic import Field, StrictBool, StrictInt, TypeAdapter, model_validator
from typing_extensions import Annotated

from mason.const import DISPATCH_FILE, FINISH, SANDBOX_OUTPUT
from mason.exceptions import DispatchError
from mason.helpers import prompt_paths
from mason.models.base import Strict, read_yaml


class Step(Strict):
    next: Annotated[list[str], Field(min_length=1)]
    submit: StrictBool = False


class ParallelStep(Step):
    parallel: str
    instructions: Optional[Annotated[
        list[Annotated[str, Field(pattern=r"\S")]], Field(min_length=1),
    ]] = None
    max_agents: Optional[Annotated[StrictInt, Field(gt=0)]] = None
    next: Annotated[list[str], Field(min_length=1, max_length=1)]
    submit: Literal[False] = False

    @model_validator(mode="after")
    def check_instructions(self):
        if (self.instructions is None) == (self.max_agents is None):
            raise ValueError("Set either instructions or max_agents.")
        return self


Workflow = Annotated[dict[str, Union[Step, ParallelStep]], Field(min_length=1)]


def load_workflow(root: Path, name: str) -> Workflow:
    """
    Load the workflow and check its prompts and transitions.
    """
    data = read_yaml(root / "workflows" / f"{name}.yaml")
    workflow = TypeAdapter(Workflow).validate_python(data)

    roles = {role for role, step in workflow.items() if not isinstance(step, ParallelStep)}
    parallel = [step for step in workflow.values() if isinstance(step, ParallelStep)]
    prompts = roles | {step.parallel for step in parallel}
    missing = prompts.difference(prompt_paths(root))
    if missing:
        raise ValueError(f"workflow {name}: no prompt file for {', '.join(sorted(missing))}")

    unknown = {choice for step in workflow.values() for choice in step.next} - set(workflow) - {FINISH}
    if unknown:
        raise ValueError(f"workflow {name}: unknown roles: {', '.join(sorted(unknown))}")
    first = next(iter(workflow.values()))
    if isinstance(first, ParallelStep) and first.max_agents is not None:
        raise ValueError(f"Workflow {name} starts with a dynamic parallel step. Add a preceding role.")
    for step in parallel:
        if step.next[0] not in roles and step.next[0] != FINISH:
            raise ValueError(f"workflow {name}: nested parallel steps are unsupported")
    return workflow


def load_dispatch(output: Path, max_agents: int) -> list[str]:
    """
    Read one instruction per worker from the previous session's dispatch.yaml.
    Require at least one instruction and at most max_agents.
    """
    path = output / DISPATCH_FILE
    sandbox_path = SANDBOX_OUTPUT / DISPATCH_FILE
    if path.is_symlink() or not path.is_file():
        raise DispatchError(f"Write a regular file at {sandbox_path}.")

    try:
        instructions = read_yaml(path)
    except (UnicodeError, yaml.YAMLError) as error:
        raise DispatchError(f"Use valid YAML in {sandbox_path}.") from error

    if (not isinstance(instructions, list) or not 1 <= len(instructions) <= max_agents
            or any(not isinstance(item, str) or not item.strip() for item in instructions)):
        raise DispatchError(f"Write a list of 1 to {max_agents} nonempty strings in {sandbox_path}.")
    return instructions
