"""
Tasks and the file access they give to the agent.
"""
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, NamedTuple, Optional, Union

import yaml
from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator
from typing_extensions import Annotated

from mason.const import POLICY_DIR, ROOTS
from mason.helpers import kernel_path


# A misspelled key fails instead of being dropped
class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def read_yaml(path: Path) -> Any:
    with open(path) as f:
        return yaml.safe_load(f)


class Policy(Strict):
    """
    Grants in policies/<name>.yaml as Mason-relative globs.
    {kernel} is the kernel folder in Tessera and {sweep} is the trial sweep.
    """
    read_only: list[str] = []
    read_write: list[str] = []


class FileAccess(Policy):
    """
    The listed policies plus inline grants.
    """
    policy: Annotated[list[str], Field(min_length=1)]


class Access(NamedTuple):
    """
    Resolved file access of a task. Sandbox mounts and submission staging both use it.
    """
    read_only: set[Path]  # paths under /ro
    read_write: set[Path]  # paths under /work


Metric = Literal["area", "latency", "power"]  # Tessera ranks by these, smaller is better
Scalar = Union[StrictInt, float, str, bool]


class Task(Strict):
    """
    The kernel, what the agent can see and edit, what to run and how to rank designs.
    """
    kernel: str
    file_access: FileAccess
    agents: Annotated[list[str], Field(min_length=1)]
    workflows: Annotated[list[str], Field(min_length=1)]  # Mason runs every agent with every workflow
    to: str = "syn"  # the Tessera stage that each submission runs to
    fixed_params: dict[str, Scalar] = {}
    var_params: dict[str, Annotated[list[Scalar], Field(min_length=1)]] = {}
    target: Annotated[list[Metric], Field(min_length=1, max_length=2)]  # minimize first, then break ties
    # For example 3%: designs this close on the first metric are equal
    tie: Optional[Annotated[str, Field(pattern=r"^\d+(\.\d+)?%$")]] = None
    deadline: Annotated[StrictInt, Field(gt=0)]  # minutes for each trial
    metrics_only: bool = False  # feedback has no reports

    @model_validator(mode="after")
    def check(self):
        if len(set(self.agents)) != len(self.agents):
            raise ValueError("List each agent only once")
        if len(set(self.workflows)) != len(self.workflows):
            raise ValueError("List each workflow only once")

        both = sorted(set(self.fixed_params) & set(self.var_params))
        if both:
            raise ValueError(f"parameters in both fixed_params and var_params: {', '.join(both)}")

        if len(set(self.target)) != len(self.target):
            raise ValueError("target metrics must be different")
        if self.tie is not None and len(self.target) != 2:
            raise ValueError("tie needs a second target metric")
        return self


@lru_cache(maxsize=None)
def load_policy(name: str) -> Policy:
    return Policy.model_validate(read_yaml(POLICY_DIR / f"{name}.yaml") or {})


def load_task(path: Path, agents: set[str]) -> Task:
    """
    Load one task file. Its agents and policies must exist.
    """
    task = Task.model_validate(read_yaml(path))

    unknown = [a for a in task.agents if a not in agents]
    if unknown:
        raise ValueError(f"unknown agents: {', '.join(unknown)}")

    missing = [n for n in task.file_access.policy if not (POLICY_DIR / f"{n}.yaml").is_file()]
    if missing:
        raise ValueError(f"unknown policies: {', '.join(missing)}")

    for name in task.file_access.policy:
        load_policy(name)
    return task


def expand_grant(grant: str, kernel: Path) -> set[Path]:
    """
    Replace {kernel} with the task's kernel directory and expand wildcards in one policy entry.
    Return the matching file paths relative to the Mason root.
    """
    pattern = Path(grant.replace("{kernel}", str(kernel)))
    if len(pattern.parts) < 2 or pattern.parts[0] not in ROOTS or ".." in pattern.parts:
        raise ValueError(f"Invalid file grant: {grant}")

    root, *parts = pattern.parts
    base = ROOTS[root]
    files = set()
    for source in base.glob("/".join(parts)):
        path = Path(root) / source.relative_to(base)
        if source.resolve() != source or any(part.startswith(".") for part in path.parts):
            raise ValueError(f"Invalid file grant: {path}")
        if source.is_file():
            files.add(path)

    if not files:
        raise ValueError(f"No files match {grant}")
    return files


def resolve_access(task: Task) -> Access:
    """
    Merge policy and task grants. Read-write wins when a file appears in both.
    """
    kernel = kernel_path(task.kernel)

    policies = [load_policy(name) for name in task.file_access.policy] + [task.file_access]
    read_only = set()
    read_write = set()
    for policy in policies:
        for grant in policy.read_only:
            read_only |= expand_grant(grant, kernel)
        for grant in policy.read_write:
            if grant == "{sweep}":
                read_write.add(Path("sweep.yaml"))
            else:
                read_write |= expand_grant(grant, kernel)

    return Access(read_only - read_write, read_write)
