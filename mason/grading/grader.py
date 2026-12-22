"""
Host side of mason submit: stage, grade, select the winner and verify it.
"""
from pathlib import Path
from typing import ContextManager, Literal, Optional

from mason.models.results import Score, Submission, Winner
from mason.models.task import Access, Task


def stage(task: Task, access: Access, workspace: Path, dest: Path) -> list[str]:
    """
    Freeze and copy only the read_write files of access into dest. Check the sweep against
    fixed_params and var_params. Return violations: extra files, links, path escapes and
    raw tool directives. An empty list accepts the submission.
    """
    raise NotImplementedError


def serve(sockets: Path, trial_dir: Path, task: Task, access: Access, deadline: float,
          threads: Optional[int], procs: Optional[int]) -> ContextManager[list[Submission]]:
    """
    Serve sockets/submit.sock and yield the list of submissions. Finish active grading on exit.
    Use the private seeds in the run config and the time left before the Unix deadline.
    """
    raise NotImplementedError


def request(socket: Path, workspace: Path) -> Score:
    """
    Sandbox side: send one submission request and wait for its Score.
    """
    raise NotImplementedError


def select(task: Task, submissions: list[Submission]) -> Optional[Winner]:
    """
    Rank eligible designs across all submissions with Tessera's selection rules.
    """
    raise NotImplementedError


def verify(task: Task, winner: Winner, trial_dir: Path) -> Literal["verified", "failed"]:
    """
    Restore the winner in a fresh copy and run through RTL on the second private seed.
    A failure fails the trial; the runner-up is never tried.
    """
    raise NotImplementedError
