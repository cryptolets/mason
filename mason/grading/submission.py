"""
Save the approved files before the grader reads them.
"""
import os
import shutil
import stat
from pathlib import Path

import yaml

from mason.const import SWEEP_FILE, TRIMMED_DIR
from mason.grading.source import check_sources
from mason.grading.sweep import check_kernel, prepare_sweep, write_full_sweep
from mason.helpers import inputs_dir, kernel_path
from mason.models.access import Access
from mason.models.base import read_yaml
from mason.models.task import Task


def snapshot(workspace: Path, dest: Path, access: Access) -> set[Path]:
    """
    Copy approved files from the workspace into this submission for grading and replay.
    Return their paths relative to the workspace.
    """
    # By default, fwalk silently skips directories it cannot read.
    def raise_walk_error(error: OSError) -> None:
        raise error

    if not access.read_write:
        raise ValueError("The task has no editable files")

    copied = set()

    # Keep each directory open so a link swap cannot redirect a read to the host.
    for folder, dirs, files, fd in os.fwalk(workspace, onerror=raise_walk_error):
        relative = Path(folder).relative_to(workspace)
        for name in dirs:
            if not stat.S_ISDIR(os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode):
                raise ValueError(f"Remove the link at {relative / name}")

        for name in files:
            path = relative / name
            if not access.can_write(path):
                continue

            out = dest / path
            out.parent.mkdir(parents=True, exist_ok=True)
            handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            with os.fdopen(handle, "rb") as source, out.open("xb") as target:
                info = os.fstat(handle)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise ValueError(f"Use a regular file without links for {path}")
                shutil.copyfileobj(source, target)
            copied.add(path)

    # Mason requires the files it provided. The agent can remove its own helper headers.
    missing = access.read_write - copied
    if missing:
        raise ValueError(f"Missing file {min(missing)}")
    return copied


def prepare_submission(task: Task, trial: Path, access: Access, submission: Path,
                       seed: int) -> tuple[set[Path], list[str]]:
    """
    Check only the saved copy. Keep the complete sweep beside the submitted sources.
    """
    saved = submission / "files"
    files = set()
    try:
        files = snapshot(trial / "workspace", saved, access)
        inputs = inputs_dir(trial) / TRIMMED_DIR.name
        target = kernel_path(task.kernel) / "kernel.yaml"

        kernel = None
        additions = set()
        new_children = set()
        for path in files:
            if path.name != "kernel.yaml":
                continue
            root = inputs if path == target else trial / "scaffolds"
            original = root / path.relative_to("tessera")
            proposed = read_yaml(saved / path)
            if not isinstance(proposed, dict):
                raise ValueError(f"Use a map for {path}")
            new_params = check_kernel(read_yaml(original), proposed)

            # Only the target kernel can add parameters to the task sweep.
            if path == target:
                kernel, additions = proposed, new_params
            else:
                new_children.add(path.parent.name)

        if kernel is None:
            kernel = read_yaml(inputs / target.relative_to("tessera"))

        # For code-only submissions, the task supplies the entire sweep.
        sweep_path = Path(SWEEP_FILE)
        content = read_yaml(saved / sweep_path) if sweep_path in files else {"sweep": {}}
        curves = inputs / "reference" / "curves.yaml"
        chosen = prepare_sweep(task, kernel, content, additions, new_children, curves)
        write_full_sweep(chosen, seed, submission / sweep_path)
        files.add(sweep_path)

        violations = check_sources(saved, files)
        if violations:
            return files, ["Remove these prohibited tokens and submit again.", *violations]

        for path in files:
            main_header = f"{path.parent.parent.name}_impl.h"
            if path.name == main_header and not (saved / path).stat().st_size:
                raise ValueError(f"Write the implementation in {path}")

    except (yaml.YAMLError, ValueError) as error:
        violations = [str(error)]
    except (TypeError, RecursionError):
        violations = ["Check the types and structure of the submitted YAML files."]
    except OSError:
        violations = ["Mason could not read the submission files. Check the files and submit again."]

    return files, violations
