"""
The decisions of a trial: run and score each submission, select the winner and verify it.
"""
import logging
import shutil
import time
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal, Optional

import yaml

from mason.const import SWEEP_FILE, TRIMMED_DIR
from mason.grading.sweep import check_sweep, write_full_sweep
from mason.grading.tessera import analyze, best_design, build, read_score, save_designs
from mason.models.results import Score, Submission, Winner
from mason.models.task import Task

logger = logging.getLogger('mason')


def run_and_score(trial_dir: Path, task: Task, deadline: float, threads: int, procs: int,
                  index: int) -> Submission:
    """
    Run Tessera on the workspace sweep, score the designs and keep the records in submissions/<index>/.
    """
    dest = trial_dir / "submissions" / str(index)
    dest.mkdir(parents=True)
    now = datetime.now()
    minutes = max(0, int((deadline - time.time()) // 60))
    logger.info("Grading %s in %s", SWEEP_FILE, dest)

    chosen, violations = check_sweep(task, trial_dir)
    if minutes == 0:
        violations.append("less than one minute is left in the trial")

    if violations:
        score = Score(status="rejected", violations=violations)
    else:
        config = yaml.safe_load((trial_dir.parents[2] / "config.yaml").read_text())
        write_full_sweep(task, chosen, config["search_seed"], dest / SWEEP_FILE)

        # Each submission gets a fresh copy, so it cannot reuse an earlier build.
        with TemporaryDirectory(prefix="mason-grade-") as tmp:
            root = Path(tmp) / "tessera"
            record = build(task.kernel, dest, root, task.to, threads, procs, "--deadline", str(minutes))
            if record is None:
                logger.warning("Tessera did not start. See %s", dest / "run.log")
                score = Score(status="error")
            else:
                score = read_score(task, dest, root, record)
                save_designs(task.kernel, root, trial_dir / "designs", index)

    logger.info("Submission %d: %s", index, score.status)
    submission = Submission(index=index, time=now, files=[SWEEP_FILE], minutes_left=minutes, score=score)
    (dest / "submission.json").write_text(submission.model_dump_json(indent=2))
    return submission


def select(task: Task, submissions: list[Submission], trial_dir: Path) -> Optional[Winner]:
    """
    Pick the best design of all submissions with Tessera's selection rules.
    """
    best = best_design(task, TRIMMED_DIR, "--build", str(trial_dir / "designs"))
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
    dest = trial_dir / "final"
    dest.mkdir()
    logger.info("Verifying design %s of submission %d", winner.design, winner.submission)

    config = yaml.safe_load((trial_dir.parents[2] / "config.yaml").read_text())
    sweep = yaml.safe_load((trial_dir / "submissions" / str(winner.submission) / SWEEP_FILE).read_text())
    sweep["flags"]["test_seed"] = config["final_seed"]
    (dest / SWEEP_FILE).write_text(yaml.safe_dump(sweep, sort_keys=False))

    with TemporaryDirectory(prefix="mason-verify-") as tmp:
        root = Path(tmp) / "tessera"
        build(task.kernel, dest, root, "pwr", threads, procs, "--designs", winner.design)
        rows = analyze(task.kernel, root)
        correct = best_design(task, root) is not None
        if (root / "build").is_dir():
            shutil.copytree(root / "build", dest / "build", symlinks=True)

    row = rows[0] if rows else {}
    winner.final_metrics = row
    if correct:
        return "verified"

    # A failed test or missed timing is a design fault. A tool or license problem
    # is the likely cause of any other stop.
    if row.get("failed") in ("cpp", "rtl", "gls") or row.get("done") == "pwr":
        return "failed"
    logger.warning("Tessera did not finish the flow. See %s", dest / "run.log")
    return "interrupted"
