"""
Tasks: the kernel, the limits for the agent and how to rank designs.
"""
from pathlib import Path
from typing import Any, Literal, Optional, Union

from pydantic import Field, StrictInt
from typing_extensions import Annotated

from mason.helpers import kernel_path
from mason.models.access import FileAccess, load_policy, resolve_access
from mason.models.base import Strict, read_yaml


Metric = Literal["area", "latency", "power"]  # Tessera ranks by these, smaller is better
Scalar = Union[StrictInt, float, str, bool]
Choices = Annotated[list[Scalar], Field(min_length=1)]
Flag = Union[Scalar, dict[str, list[str]]]  # blackbox maps a kernel to its children


class Range(Strict):
    """
    Limits for a number. Both ends are allowed.
    """
    min: float
    max: float

    def __contains__(self, value: Any) -> bool:
        return isinstance(value, (int, float)) and self.min <= value <= self.max


# What the agent can select: values from a list, numbers in a range, or a map of these
Limit = Union[Choices, Range, dict[str, Union[Choices, dict[str, Range]]]]


class Task(Strict):
    """
    The kernel, what the agent can see and edit, what to run and how to rank designs.
    """
    kernel: str
    implementation: Literal["template", "existing"] = "template"
    instructions: str = ""
    file_access: FileAccess
    agents: Annotated[list[str], Field(min_length=1)]
    workflows: Annotated[list[str], Field(min_length=1)]  # Mason runs every agent with every workflow
    to: str = "syn"  # the Tessera stage that each submission runs to
    target: Annotated[list[Metric], Field(min_length=1, max_length=2)]  # minimize first, then break ties
    # For example 3%: designs this close on the first metric are equal
    tie: Optional[Annotated[str, Field(pattern=r"^\d+(\.\d+)?%$")]] = None
    max_latency_cycles: Optional[Annotated[StrictInt, Field(ge=0)]] = None
    max_area: Optional[Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)]] = None
    deadline: Annotated[StrictInt, Field(gt=0)]  # minutes for each trial
    metrics_only: bool = False  # feedback has no reports
    fixed_params: dict[str, Union[Scalar, list[str]]] = {}
    var_params: dict[str, Limit] = {}
    fixed_flags: dict[str, Flag] = {}
    var_flags: dict[str, Limit] = {}

    @property
    def main_header(self) -> Path:
        return kernel_path(self.kernel) / "impl" / f"{self.kernel}_impl.h"


def load_task(root: Path, path: Path, agents: set[str]) -> Task:
    """
    Load one task file. Its agents and policies must exist.
    """
    task = Task.model_validate(read_yaml(path))

    unknown = [a for a in task.agents if a not in agents]
    if unknown:
        raise ValueError(f"unknown agents: {', '.join(unknown)}")

    if task.implementation == "existing":
        access = resolve_access(root, task.kernel, task.file_access)
        if task.main_header not in access.sources:
            raise ValueError(f"implementation: existing requires write access to {task.main_header}")
    else:
        for name in task.file_access.policy:
            load_policy(root, name)

    return task
