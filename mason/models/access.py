"""
The files that a task lets the agent see and edit.
"""
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from pydantic import Field
from typing_extensions import Annotated

from mason.const import POLICY_DIR, ROOTS
from mason.helpers import kernel_path
from mason.models.base import Strict, read_yaml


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
    Resolved file access of a task. Sandbox mounts and submission checks both use it.
    """
    read_only: set[Path]  # paths under /ro
    read_write: set[Path]  # paths under /work


@lru_cache(maxsize=None)
def load_policy(name: str) -> Policy:
    return Policy.model_validate(read_yaml(POLICY_DIR / f"{name}.yaml") or {})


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


def resolve_access(kernel_name: str, file_access: FileAccess) -> Access:
    """
    Merge policy and task grants. Read-write wins when a file appears in both.
    """
    kernel = kernel_path(kernel_name)

    policies = [load_policy(name) for name in file_access.policy] + [file_access]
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
