"""
What a run records: token counts, scores, submissions and one result row per trial.
"""
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, NamedTuple, Optional

from pydantic import Field, NonNegativeInt, model_validator
from typing_extensions import Annotated

from mason.models.base import Strict

Count = Optional[NonNegativeInt]  # null when the CLI does not report it


class Tokens(Strict):
    """
    Input includes cache reads and writes, output includes reasoning,
    and total is input plus output.
    """
    input: Count = None
    cache_read: Count = None
    cache_write: Count = None
    output: Count = None
    reasoning: Count = None
    total: Count = None

    @model_validator(mode="after")
    def check(self):
        def over(part, whole):
            return part is not None and whole is not None and part > whole

        cache = (self.cache_read or 0) + (self.cache_write or 0)
        if over(cache, self.input) or over(self.reasoning, self.output):
            raise ValueError("cache counts must fit in input and reasoning in output")
        if None not in (self.input, self.output, self.total) and self.total != self.input + self.output:
            raise ValueError("total must equal input plus output")
        return self


def total_tokens(sessions: dict[str, Tokens]) -> Tokens:
    # A partial count would understate the cost of a trial.
    totals = {}
    for field in Tokens.model_fields:
        counts = [getattr(tokens, field) for tokens in sessions.values()]
        if counts and None not in counts:
            totals[field] = sum(counts)
    return Tokens(**totals)


class AgentResult(NamedTuple):
    """
    What run_agent returns to run_trial after one session. Mason does not save it.
    """
    tokens: Tokens
    next_role: Optional[str]  # the role or finish that the session selected
    interrupted: bool  # a usage limit or a CLI error stopped the session


class Score(Strict):
    """
    The feedback that one submission returns to the agent.
    """
    status: Literal["ok", "failed", "rejected", "error"]  # error: Tessera stopped, not a design fault
    violations: list[str] = []  # why Mason or Tessera rejected the submission
    warnings: list[str] = []  # settings that Tessera ignored and designs that it skipped
    designs: dict[str, dict[str, Any]] = {}  # design hash -> parameters, metrics and the failed stage, if any
    best: Optional[str] = None  # design hash of the best correct design that meets timing
    reports: dict[str, str] = {}  # approved redacted reports; empty with metrics_only
    designs_skipped: NonNegativeInt = 0  # designs that Tessera did not start before the deadline


class Submission(Strict):
    """
    One accepted or rejected submission, in submissions/<k>/.
    """
    index: NonNegativeInt
    time: datetime
    role: Optional[str] = None
    files: list[Path]  # staged files, relative to the workspace
    minutes_left: NonNegativeInt  # the deadline that Tessera got
    score: Score


class Winner(Strict):
    """
    The best design across all submissions of a trial.
    """
    submission: NonNegativeInt
    design: str  # design hash
    metrics: dict[str, Any]  # parameters and measurements from the submission
    final_metrics: dict[str, Any] = {}  # the same from verify, with gate-level simulation and power


class TrialResult(Strict):
    """
    One row of results.jsonl. Interrupted trials stay apart from completed ones.
    """
    run_id: str
    trial_id: str
    task: str
    agent: str
    workflow: str
    trial: Annotated[int, Field(ge=1)]
    outcome: Literal["verified", "failed", "no_submission", "interrupted"]
    winner: Optional[Winner] = None
    submissions: NonNegativeInt = 0
    minutes: float  # wall time of the trial
    tokens: Tokens = Tokens()
    sessions: dict[str, Tokens] = {}  # session name -> tokens

    @model_validator(mode="after")
    def check(self):
        if self.outcome == "verified" and self.winner is None:
            raise ValueError("a verified trial needs a winner")
        if self.outcome == "no_submission" and (self.submissions or self.winner):
            raise ValueError("a trial without submissions has no winner")
        if self.outcome in ("verified", "failed") and not self.submissions:
            raise ValueError("a verified or failed trial needs a submission")
        return self


def append_result(run_dir: Path, result: TrialResult) -> None:
    """
    Add one row to run_dir/results.jsonl.
    """
    with (run_dir / "results.jsonl").open("a") as f:
        f.write(result.model_dump_json() + "\n")


def save_summary(trial_dir: Path, result: TrialResult) -> None:
    (trial_dir / "summary.json").write_text(result.model_dump_json(indent=2))


def load_summary(trial_dir: Path) -> Optional[TrialResult]:
    """
    Return the saved result of a trial, or None if the trial did not get that far.
    """
    path = trial_dir / "summary.json"
    return TrialResult.model_validate_json(path.read_text()) if path.is_file() else None
