"""
Run Tessera on a submission and read its results.
"""
import json
import logging
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

from mason.const import SWEEP_FILE
from mason.models.results import Score
from mason.models.task import Task

logger = logging.getLogger('mason')

TESSERA = [sys.executable, "-m", "tessera"]

# Only these log messages go to the agent. Others can contain host paths or the private seed.
SWEEP_ERROR = re.compile(r"^(?:  Value error, (.*?) \[type=.*|ValueError: (.*))$", re.MULTILINE)
SWEEP_WARNING = re.compile(r"\[WARNING\] (Skipped \d+ design.*|.* no effect)$", re.MULTILINE)


def build(tessera_org: Path, tessera_copy: Path, results_dir: Path, kernel: str, to: str,
          threads: int, procs: int, *options: str) -> Optional[dict]:
    """
    Copy tessera_org to tessera_copy and run results_dir/sweep.yaml there up to one stage.
    Save the log and the run record in results_dir.
    Return the record, or None if Tessera did not start.
    """
    shutil.copytree(tessera_org, tessera_copy)

    command = [
        *TESSERA, "run", kernel,
        "--sweep", str(results_dir / SWEEP_FILE),
        "--to", to,
        "--threads", str(threads),
        "--threads-per-process", str(procs),
        *options,
    ]
    with (results_dir / "run.log").open("w") as log:
        subprocess.run(command, cwd=tessera_copy, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)

    # Tessera writes this record even when the run stops early.
    records = list((tessera_copy / "build" / "runs").glob("run_*.json"))
    if not records:
        return None
    record = json.loads(records[0].read_text())
    (results_dir / "run.json").write_text(json.dumps(record, indent=2))
    return record


def analyze(kernel: str, tessera_dir: Path, *options: str) -> list[dict]:
    """
    Return one row for each design that passed HLS or failed a stage.
    """
    result = subprocess.run([*TESSERA, "analyze", kernel, "--json", *options],
                            cwd=tessera_dir, capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def best_design(task: Task, tessera_dir: Path, *options: str) -> Optional[str]:
    """
    Return the name of the best design for the task target, or None if no design is correct and meets timing.
    """
    rule = ["--best", task.target[0]]
    if task.tie:
        rule += ["--tie", task.tie]
    if len(task.target) > 1:
        rule += ["--then", task.target[1]]

    rows = analyze(task.kernel, tessera_dir, *rule, *options)
    return rows[0]["design"] if rows else None


def read_score(task: Task, tessera_copy: Path, results_dir: Path, record: dict) -> Score:
    """
    Read the results that build left in tessera_copy. Save the row of each design in results_dir.
    """
    rows = analyze(task.kernel, tessera_copy)
    best = best_design(task, tessera_copy)
    (results_dir / "designs.json").write_text(json.dumps(rows, indent=2))
    log = (results_dir / "run.log").read_text(errors="replace")

    errors = [first or second for first, second in SWEEP_ERROR.findall(log)]
    if not rows and errors:
        return Score(status="rejected", violations=errors)
    if not rows:
        logger.warning("Tessera stopped before it built a design. See %s", results_dir / "run.log")
        return Score(status="error")

    return Score(
        status="ok" if best else "failed",
        designs={row.pop("design"): row for row in rows},
        best=best,
        warnings=SWEEP_WARNING.findall(log),
        designs_skipped=len(record.get("skipped", [])),
    )


def save_designs(kernel: str, tessera_copy: Path, designs_dir: Path, index: int) -> None:
    """
    Copy the files that analyze reads to designs_dir/<kernel>/<index>-<hash>/.
    Two submissions can build the same design, so the name has the submission index.
    """
    for design in (tessera_copy / "build" / kernel).glob("*/design.yaml"):
        folder = design.parent
        for name in ("design.yaml", "status.yaml", "package/manifest.yaml"):
            if (folder / name).is_file():
                copy = designs_dir / kernel / f"{index}-{folder.name}" / name
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(folder / name, copy)
