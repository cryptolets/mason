"""
The decisions of a trial: run and score each submission, select the winner and verify it.
"""
import logging
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Literal, Optional

from mason.const import SWEEP_FILE, TRIMMED_DIR
from mason.grading.feedback import save_feedback
from mason.grading.submission import prepare_submission
from mason.grading.sweep import write_full_sweep
from mason.grading.tessera import analyze, best_design, build, read_score, save_designs
from mason.helpers import inputs_dir
from mason.models.access import Access
from mason.models.base import read_yaml
from mason.models.results import Score, Submission, Winner
from mason.models.task import Task

logger = logging.getLogger('mason')


def run_and_score(trial_dir: Path, task: Task, access: Access, deadline: float, threads: int, procs: int,
                  index: int) -> Submission:
    """
    Check the submission, score the designs and keep the build in submissions/<index>/.
    """
    results_dir = trial_dir / "submissions" / str(index)
    results_dir.mkdir(parents=True)
    now = datetime.now()
    logger.info("Grading submission %d in %s", index, results_dir)

    config = read_yaml(trial_dir.parents[2] / "config.yaml")
    saved, violations = prepare_submission(task, trial_dir, access, results_dir, config["search_seed"])
    files = sorted(saved)

    minutes = max(0, int((deadline - time.time()) // 60))
    if minutes == 0:
        violations.append("less than one minute is left in the trial")

    if violations:
        score = Score(status="rejected", violations=violations)
    else:
        tessera_copy = results_dir / "tessera"
        record = build(results_dir, results_dir, files, task.kernel, task.to,
                       threads, procs, "--deadline", str(minutes))
        if record is None:
            logger.warning("Tessera did not start. See %s", results_dir / "run.log")
            score = Score(status="error")
        else:
            try:
                score = read_score(task, tessera_copy, results_dir, record)
            except subprocess.CalledProcessError:
                logger.warning("Tessera could not analyze %s", results_dir)
                score = Score(status="rejected", violations=["Check the kernel declaration and sweep."])

            if score.status == "ok":
                save_designs(task.kernel, tessera_copy, trial_dir / "designs", index)

            if not task.metrics_only and (results_dir / "designs.json").is_file():
                try:
                    save_feedback(task.kernel, results_dir, trial_dir / "feedback" / str(index))
                except OSError as error:
                    logger.warning("Could not save feedback for submission %d: %s", index, error)

    logger.info("Submission %d: %s", index, score.status)
    submission = Submission(index=index, time=now, files=files, minutes_left=minutes, score=score)
    (results_dir / "submission.json").write_text(submission.model_dump_json(indent=2))
    return submission


def select(task: Task, submissions: list[Submission], trial_dir: Path) -> Optional[Winner]:
    """
    Pick the best design of all submissions with Tessera's selection rules.
    """
    best = best_design(task, inputs_dir(trial_dir) / TRIMMED_DIR.name, "--build", str(trial_dir / "designs"))
    if best is None:
        return None

    index, design = best.split("-", 1)
    submission = submissions[int(index) - 1]
    return Winner(submission=submission.index, design=design, metrics=submission.score.designs[design])


def verify(task: Task, winner: Winner, trial_dir: Path,
           threads: int, procs: int) -> Literal["verified", "failed", "interrupted"]:
    """
    Run the full flow for the winner, through power analysis, in a fresh copy and with the second private seed.
    Keep the build in final/. If the design fails, do not try the next best design.
    """
    results_dir = trial_dir / "final"
    results_dir.mkdir()
    logger.info("Verifying design %s of submission %d", winner.design, winner.submission)

    config = read_yaml(trial_dir.parents[2] / "config.yaml")
    submission = trial_dir / "submissions" / str(winner.submission)
    saved = Submission.model_validate_json((submission / "submission.json").read_text())
    sweep = read_yaml(submission / SWEEP_FILE)
    write_full_sweep(sweep, config["final_seed"], results_dir / SWEEP_FILE)

    tessera_copy = results_dir / "tessera"
    build(submission, results_dir, saved.files, task.kernel, "pwr",
          threads, procs, "--designs", winner.design)
    rows = analyze(task.kernel, tessera_copy)
    row = next((row for row in rows if row["design"] == winner.design), {})
    winner.final_metrics = row
    if row.get("done") == "pwr" and best_design(task, tessera_copy) == winner.design:
        return "verified"

    # A failed test or missed timing is a design fault. A tool or license problem
    # is the likely cause of any other stop.
    if row.get("failed") in ("cpp", "rtl", "gls") or row.get("done") == "pwr":
        return "failed"
    logger.warning("Tessera did not finish the flow. See %s", results_dir / "run.log")
    return "interrupted"
