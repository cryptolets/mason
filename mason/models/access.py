"""
The files that a task lets the agent see and edit.
"""
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import Field
from typing_extensions import Annotated

from mason.const import SWEEP_FILE, TRIMMED_DIR, VENDOR_DIR
from mason.helpers import kernel_path
from mason.models.base import Strict, read_yaml


class Policy(Strict):
    """
    File patterns start with tessera/, kb/ or vendor/. The {kernel} placeholder names the target folder.
    The {sweep} grant permits sweep edits.
    """
    read_only: list[str] = []
    read_write: list[str] = []


class FileAccess(Policy):
    """
    The listed policies plus inline grants.
    """
    policy: Annotated[list[str], Field(min_length=1)]


@dataclass
class Access:
    """
    The files that the agent can read and edit in one trial.
    """
    read_only: dict[Path, Path]  # path under /ro -> host file
    read_write: set[Path]  # required paths under /work
    header_dirs: set[Path] = field(default_factory=set)
    sources: dict[Path, Path] = field(default_factory=dict)  # original files for write grants

    def can_write(self, path: Path) -> bool:
        return path in self.read_write or (
            path.parent in self.header_dirs and path.suffix == ".h" and not path.name.startswith(".")
        )

    def check_writes(self, kernel: Path) -> None:
        for path in self.read_write:
            if path == Path(SWEEP_FILE) or path == kernel / "kernel.yaml":
                continue
            if path.parent == kernel / "impl" and path.suffix == ".h":
                continue
            raise ValueError(f"Invalid write grant for {path}. Only the target kernel and sweep are writable.")


def load_policy(root: Path, name: str) -> Policy:
    try:
        data = read_yaml(root / "policies" / f"{name}.yaml")
        return Policy.model_validate({} if data is None else data)
    except OSError as error:
        raise ValueError(f"Cannot read policy {name!r}: {error.strerror}") from error
    except ValueError as error:
        raise ValueError(f"Invalid policy {name!r}: {error}") from error


def expand_grant(root: Path, grant: str, kernel: Path) -> dict[Path, Path]:
    """
    Replace {kernel} with the task's kernel directory and expand wildcards in one policy entry.
    Return each matching path, for example kb/guide.md, with its host file.
    """
    bases = {"tessera": root / TRIMMED_DIR.name, "kb": root / "kb", "vendor": VENDOR_DIR}
    pattern = Path(grant.replace("{kernel}", str(kernel)))
    if len(pattern.parts) < 2 or pattern.parts[0] not in bases or ".." in pattern.parts:
        raise ValueError(f"Invalid file grant: {grant}")

    first, *parts = pattern.parts
    base = bases[first]
    files = {}
    for source in base.glob("/".join(parts)):
        path = Path(first) / source.relative_to(base)
        if source.resolve() != source or any(part.startswith(".") for part in path.parts):
            raise ValueError(f"Invalid file grant: {path}")
        if source.is_file():
            files[path] = source

    if not files:
        raise ValueError(f"No files match {grant}")
    return files


def resolve_access(root: Path, kernel_name: str, file_access: FileAccess) -> Access:
    """
    Merge policy and task grants. Read-write wins when a file appears in both.
    root is the inputs folder of the run.
    """
    kernel = kernel_path(kernel_name)

    policies = [load_policy(root, name) for name in file_access.policy] + [file_access]
    read_only = {}
    read_write = set()
    header_dirs = set()
    sources = {}
    for policy in policies:
        for grant in policy.read_only:
            read_only.update(expand_grant(root, grant, kernel))
        for grant in policy.read_write:
            if grant == "{sweep}":
                read_write.add(Path(SWEEP_FILE))
            else:
                paths = expand_grant(root, grant, kernel)
                sources.update(paths)
                if grant.endswith("/impl/*.h"):
                    header_dirs.update(path.parent for path in paths)
                else:
                    read_write.update(paths)

    # A wildcard requires the main header even if only helpers match.
    for folder in header_dirs:
        read_write.add(folder / f"{folder.parent.name}_impl.h")

    access = Access({}, read_write, header_dirs, sources)
    access.check_writes(kernel)
    access.read_only.update({path: source for path, source in read_only.items() if not access.can_write(path)})
    return access
