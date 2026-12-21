"""
The bwrap sandbox of one trial.
"""
from pathlib import Path
from typing import ContextManager

from mason.const import ROOTS, SANDBOX_HOME, SANDBOX_RO, SANDBOX_WORK
from mason.models.task import Access

# The minimum that programs need to start in an empty sandbox.
BASE = [
    "--ro-bind", "/usr", "/usr",         # System programs and libraries
    "--symlink", "usr/bin", "/bin",      # Scripts start with #!/bin/bash or #!/bin/sh
    "--symlink", "usr/lib", "/lib",      # Some programs use fixed /lib paths
    "--symlink", "usr/lib64", "/lib64",  # Programs find their loader in /lib64
    "--proc", "/proc",                   # Process information for the sandbox only
    "--dev", "/dev",                     # Basic devices, for example /dev/null and /dev/urandom
]


def bwrap_argv(command: list[str], read_only: dict[Path, Path], read_write: dict[Path, Path],
               env: dict[str, str], cwd: Path, network: bool = False) -> list[str]:
    """
    Return the bwrap command line that runs command in an empty sandbox.
    read_only and read_write map host paths to sandbox paths.
    """
    # A new session prevents input injection into the host terminal.
    args = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session"]
    if network:
        args.append("--share-net")
    args += BASE

    # Mount parents first. A later parent mount hides its children.
    mounts = [(dest, "--ro-bind", src) for src, dest in read_only.items()]
    mounts += [(dest, "--bind", src) for src, dest in read_write.items()]
    for dest, flag, src in sorted(mounts):
        args += [flag, str(src), str(dest)]

    # Host variables can contain credentials.
    args.append("--clearenv")
    for name, value in env.items():
        args += ["--setenv", name, value]

    return args + ["--chdir", str(cwd), "--"] + command


def trial_argv(access: Access, trial_dir: Path, command: list[str]) -> list[str]:
    """
    Mount workspace/ at /work, tmp/ at /tmp, home/ as HOME and each read_only file at
    /ro/<Mason path>. The sandbox has no network.
    """
    return bwrap_argv(
        command,
        read_only={ROOTS[path.parts[0]].joinpath(*path.parts[1:]): SANDBOX_RO / path
                   for path in access.read_only},
        read_write={
            trial_dir / "workspace": SANDBOX_WORK,
            trial_dir / "tmp": Path("/tmp"),
            trial_dir / "home": SANDBOX_HOME,
        },
        env={"HOME": str(SANDBOX_HOME), "PATH": "/usr/bin", "LANG": "C.UTF-8"},
        cwd=SANDBOX_WORK,
    )


def proxy(trial_dir: Path, cli: str) -> ContextManager[None]:
    """
    Allow only the provider hosts for this CLI while the trial runs.
    """
    raise NotImplementedError
