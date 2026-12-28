"""
The host handles mason new and mason submit requests from the sandbox.
"""
import json
import logging
import re
import socket
import subprocess
import threading
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from socketserver import StreamRequestHandler, UnixStreamServer
from typing import Iterator, Optional

from mason.const import SUBMIT_SOCKET, TRIMMED_DIR
from mason.grading.grader import run_and_score
from mason.grading.tessera import new_kernel
from mason.helpers import inputs_dir, kernel_path
from mason.models.access import Access
from mason.models.results import Score, Submission
from mason.models.task import Task

logger = logging.getLogger('mason')


def new_child(trial_dir: Path, access: Access, name: str) -> dict[str, str]:
    """
    Run Tessera in a private directory. Keep the scaffold for declaration checks.
    """
    if not any(path.suffix == ".h" for path in access.read_write):
        raise ValueError("The task does not allow new kernels")
    if not re.fullmatch(r"l[0-9]+_[a-zA-Z0-9_]+", name):
        raise ValueError("Use a kernel name such as l0_helper")

    original = inputs_dir(trial_dir) / TRIMMED_DIR.name
    if any((original / "kernels").glob(f"*/{name}")):
        raise ValueError(f"Kernel {name} already exists")

    kernel = kernel_path(name)
    folder = new_kernel(trial_dir, name)
    paths = [kernel / "kernel.yaml", kernel / "impl" / f"{name}_impl.h"]
    files = {str(path): (folder / path.relative_to(kernel)).read_text() for path in paths}
    access.read_write.update(paths)
    access.header_dirs.add(kernel / "impl")
    return files


class Handler(StreamRequestHandler):
    """
    Process requests in order. A child grant must take effect before the next submission.
    """
    def handle(self):
        self.connection.settimeout(5)
        command = self.rfile.readline(512).decode(errors="replace").strip()
        try:
            if command == "submit":
                submission = self.server.run_and_score(len(self.server.submissions) + 1)
                self.server.submissions.append(submission)
                reply = submission.score.model_dump_json()
            elif command.startswith("new "):
                reply = json.dumps(self.server.new_child(command[4:]))
            else:
                raise ValueError("Unknown request")
        except ValueError as error:
            reply = json.dumps({"error": str(error)})
        except (OSError, subprocess.CalledProcessError):
            logger.exception("Trial request failed")
            reply = json.dumps({"error": "Mason could not complete the request"})

        try:
            self.wfile.write(reply.encode())
        except BrokenPipeError:
            logger.warning("The agent stopped before the request finished")


@contextmanager
def serve(sockets: Path, trial_dir: Path, task: Task, access: Access, deadline: float,
          threads: int, procs: int) -> Iterator[list[Submission]]:
    """
    Serve sockets/submit.sock while a trial runs and yield the list of submissions.
    Grade one submission at a time. On exit, wait for the active one to finish.
    """
    with UnixStreamServer(str(sockets / SUBMIT_SOCKET.name), Handler) as server:
        server.submissions = []
        server.new_child = partial(new_child, trial_dir, access)
        server.run_and_score = partial(run_and_score, trial_dir, task, access, deadline, threads, procs)

        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield server.submissions
        finally:
            server.shutdown()


def request(path: Path = SUBMIT_SOCKET, child: Optional[str] = None):
    """
    Request a grade or the editable files of a new kernel.
    """
    if not path.exists():
        raise ValueError("Run this command in the trial sandbox")

    with socket.socket(socket.AF_UNIX) as sock:
        sock.connect(str(path))
        command = "submit" if child is None else f"new {child}"
        sock.sendall((command + "\n").encode())
        with sock.makefile() as reply:
            text = reply.read()

    if not text:
        raise ValueError("Mason received no reply from the trial server")
    result = json.loads(text)
    if "error" in result:
        raise ValueError(result["error"])
    return Score.model_validate(result) if child is None else result
