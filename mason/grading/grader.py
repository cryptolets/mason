"""
The decisions of a trial: run and score each submission, select the winner and verify it.
"""
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Literal, Optional

import yaml

from mason.const import SWEEP_FILE, TRIMMED_DIR
from mason.grading.feedback import save_feedback
from mason.grading.sweep import check_sweep, write_full_sweep
from mason.grading.tessera import analyze, best_design, build, read_score, save_designs
from mason.helpers import inputs_dir
from mason.models.access import Access
from mason.models.results import Score, Submission, Winner
from mason.models.task import Task

logger = logging.getLogger('mason')


def run_and_score(trial_dir: Path, task: Task, access: Access, deadline: float, threads: int, procs: int,
                  index: int) -> Submission:
    """
    Run Tessera on the workspace sweep, score the designs and keep the build in submissions/<index>/.
    """
    results_dir = trial_dir / "submissions" / str(index)
    results_dir.mkdir(parents=True)
    now = datetime.now()
    minutes = max(0, int((deadline - time.time()) // 60))
    logger.info("Grading %s in %s", SWEEP_FILE, results_dir)

    chosen, violations = check_sweep(task, trial_dir, access)
    if minutes == 0:
        violations.append("less than one minute is left in the trial")

    if violations:
        score = Score(status="rejected", violations=violations)
    else:
        config = yaml.safe_load((trial_dir.parents[2] / "config.yaml").read_text())
        write_full_sweep(chosen, config["search_seed"], results_dir / SWEEP_FILE)

        # Each submission gets a fresh copy, so it cannot reuse an earlier build.
        tessera_copy = results_dir / "tessera"
        tessera_org = inputs_dir(trial_dir) / TRIMMED_DIR.name
        record = build(tessera_org, tessera_copy, results_dir, task.kernel, task.to,
                       threads, procs, "--deadline", str(minutes))
        if record is None:
            logger.warning("Tessera did not start. See %s", results_dir / "run.log")
            score = Score(status="error")
        else:
            score = read_score(task, tessera_copy, results_dir, record)
            if score.status != "rejected":
                save_designs(task.kernel, tessera_copy, trial_dir / "designs", index)

            if not task.metrics_only:
                try:
                    save_feedback(task.kernel, results_dir, trial_dir / "feedback" / str(index))
                except OSError as error:
                    logger.warning("Could not save feedback for submission %d: %s", index, error)

    logger.info("Submission %d: %s", index, score.status)
    submission = Submission(index=index, time=now, files=[SWEEP_FILE], minutes_left=minutes, score=score)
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

    config = yaml.safe_load((trial_dir.parents[2] / "config.yaml").read_text())
    sweep = yaml.safe_load((trial_dir / "submissions" / str(winner.submission) / SWEEP_FILE).read_text())
    sweep["flags"]["test_seed"] = config["final_seed"]
    (results_dir / SWEEP_FILE).write_text(yaml.safe_dump(sweep, sort_keys=False))

    tessera_copy = results_dir / "tessera"
    tessera_org = inputs_dir(trial_dir) / TRIMMED_DIR.name
    build(tessera_org, tessera_copy, results_dir, task.kernel, "pwr",
          threads, procs, "--designs", winner.design)
    rows = analyze(task.kernel, tessera_copy)
    correct = best_design(task, tessera_copy) is not None

    row = rows[0] if rows else {}
    winner.final_metrics = row
    if correct:
        return "verified"

    # A failed test or missed timing is a design fault. A tool or license problem
    # is the likely cause of any other stop.
    if row.get("failed") in ("cpp", "rtl", "gls") or row.get("done") == "pwr":
        return "failed"
    logger.warning("Tessera did not finish the flow. See %s", results_dir / "run.log")
    return "interrupted"
