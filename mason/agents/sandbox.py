"""
The bwrap sandbox of one trial.
"""
import ssl
import sys
from pathlib import Path
from typing import Optional

from mason.agents.cli import Cli
from mason.const import (PROXY_PORT, PROXY_SOCKET, ROOT_DIR, SANDBOX_BIN, SANDBOX_FEEDBACK,
                         SANDBOX_HOME, SANDBOX_OUTPUT, SANDBOX_OUTPUTS, SANDBOX_RO, SANDBOX_WORK,
                         SUBMIT_SOCKET, TASK_COPY)
from mason.models.access import Access

VENV = Path(sys.prefix)  # contains the mason command

# Keep the host environment outside the sandbox.
SANDBOX_ENV = {
    "HOME": str(SANDBOX_HOME),
    "PATH": f"{VENV}/bin:/usr/bin",
    "LANG": "C.UTF-8",
    "HTTPS_PROXY": f"http://127.0.0.1:{PROXY_PORT}",
}

# The minimum that programs need to start in an empty sandbox.
BASE = [
    "--ro-bind", "/usr", "/usr",         # System programs and libraries
    "--symlink", "usr/bin", "/bin",      # Scripts start with #!/bin/bash or #!/bin/sh
    "--symlink", "usr/lib", "/lib",      # Some programs use fixed /lib paths
    "--symlink", "usr/lib64", "/lib64",  # Programs find their loader in /lib64
    "--proc", "/proc",                   # Process information for the sandbox only
    "--dev", "/dev",                     # Basic devices, for example /dev/null and /dev/urandom
]

# Give clients the public trust roots without mounting the host's /etc.
CA_BUNDLE = ssl.get_default_verify_paths().cafile
if CA_BUNDLE:
    BASE += ["--ro-bind", str(Path(CA_BUNDLE).resolve()), "/etc/ssl/cert.pem"]


def bwrap_command(command: list[str], read_only: dict[Path, Path], read_write: dict[Path, Path],
                  cwd: Path, network: bool = False) -> list[str]:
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

    return args + ["--chdir", str(cwd), "--"] + command


def trial_command(access: Access, trial_dir: Path, sockets: Path, cli: Cli, command: list[str], *,
                  output: Path, submit: bool, session_dir: Optional[Path] = None) -> list[str]:
    """
    Mount the session files, task inputs and allowed sockets.
    """
    read_only = {source: SANDBOX_RO / path for path, source in access.read_only.items()}
    read_only[trial_dir.parents[2] / TASK_COPY] = SANDBOX_RO / TASK_COPY
    read_only[trial_dir / "feedback"] = SANDBOX_FEEDBACK
    read_only[trial_dir / "outputs"] = SANDBOX_OUTPUTS
    read_only[sockets / PROXY_SOCKET.name] = PROXY_SOCKET
    if submit:
        read_only[sockets / SUBMIT_SOCKET.name] = SUBMIT_SOCKET
    for program, name in cli.programs.items():
        read_only[program] = SANDBOX_BIN / name

    # The mason command contains host paths, so its files keep the same paths in the sandbox.
    for path in (VENV, ROOT_DIR / "mason"):
        read_only[path] = path

    root = session_dir or trial_dir
    read_write = {
        output: SANDBOX_OUTPUT,
        root / "workspace": SANDBOX_WORK,
        root / "tmp": Path("/tmp"),
        root / "home": SANDBOX_HOME,
        **cli.mounts,
    }

    return bwrap_command(["mason", "forward"] + command, read_only, read_write, cwd=SANDBOX_WORK)
