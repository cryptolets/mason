"""
The submission socket: the host serves it, and mason submit connects to it from the sandbox.
"""
import logging
import socket
import threading
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from socketserver import StreamRequestHandler, UnixStreamServer
from typing import Iterator

from mason.const import SUBMIT_SOCKET
from mason.grading.grader import run_and_score
from mason.models.access import Access
from mason.models.results import Score, Submission
from mason.models.task import Task

logger = logging.getLogger('mason')


class Handler(StreamRequestHandler):
    """
    Handle one mason submit: run and score the workspace, and return the score as JSON.
    """
    def handle(self):
        submission = self.server.run_and_score(len(self.server.submissions) + 1)
        self.server.submissions.append(submission)
        try:
            self.wfile.write(submission.score.model_dump_json().encode())
        except BrokenPipeError:
            logger.warning("The agent stopped before submission %d finished", submission.index)


@contextmanager
def serve(sockets: Path, trial_dir: Path, task: Task, access: Access, deadline: float,
          threads: int, procs: int) -> Iterator[list[Submission]]:
    """
    Serve sockets/submit.sock while a trial runs and yield the list of submissions.
    Grade one submission at a time. On exit, wait for the active one to finish.
    """
    with UnixStreamServer(str(sockets / SUBMIT_SOCKET.name), Handler) as server:
        server.submissions = []
        server.run_and_score = partial(run_and_score, trial_dir, task, access, deadline, threads, procs)

        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield server.submissions
        finally:
            server.shutdown()


def request(path: Path = SUBMIT_SOCKET) -> Score:
    """
    Sandbox side: ask Mason to grade the workspace and wait for the score.
    """
    if not path.exists():
        raise ValueError("Run mason submit in the trial sandbox")

    with socket.socket(socket.AF_UNIX) as sock:
        sock.connect(str(path))
        with sock.makefile() as reply:
            text = reply.read()

    if not text:
        raise ValueError("Mason could not grade this submission")
    return Score.model_validate_json(text)
