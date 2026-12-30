"""
Run Tessera on a submission and read its results.
"""
import json
import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

from mason.const import SWEEP_FILE, TRIMMED_DIR
from mason.helpers import inputs_dir, kernel_path
from mason.models.base import read_yaml
from mason.models.results import Score
from mason.models.task import Task

logger = logging.getLogger('mason')

TESSERA = [sys.executable, "-m", "tessera"]

# Only these log messages go to the agent. Others can contain host paths or the private seed.
VALIDATION_ERROR = re.compile(
    r"^((?:sweep|flags|variants|design_key|kernel_key)(?:\.\w+)*|params(?:\.\w+)?)"
    r"(?:\..*)?\n  (?:Value error, )?(.*?) \[type="
    r"|^  Value error, (.*?) \[type=|^ValueError: (.*)$", re.MULTILINE
)
SWEEP_WARNING = re.compile(
    r"\[WARNING\] (Skipped \d+ design.*|.* no effect|\w+: unverified\. Skipping [\w, ]+\.)$", re.MULTILINE
)


def new_kernel(trial_dir: Path, name: str) -> Path:
    """
    Run tessera new outside the workspace so the agent cannot change the original scaffold.
    """
    scaffold = trial_dir / "scaffolds"
    kernel = kernel_path(name)
    folder = scaffold / kernel.relative_to("tessera")
    if not folder.exists():
        original = inputs_dir(trial_dir) / TRIMMED_DIR.name
        scaffold.mkdir(exist_ok=True)
        shutil.copyfile(original / "config.yaml", scaffold / "config.yaml")
        subprocess.run([*TESSERA, "new", name, kernel.parent.name], cwd=scaffold, check=True,
                       env={**os.environ, "PYTHONPATH": str(original)})
    return folder


def build(submission: Path, results_dir: Path, files: list[Path], kernel: str, to: str,
          threads: int, procs: int, *options: str) -> Optional[dict]:
    """
    Run the saved sources and sweep in a fresh copy of the run inputs.
    Save the log and the run record in results_dir.
    Return the record, or None if Tessera did not start.
    """
    trial = submission.parents[1]
    tessera_copy = results_dir / "tessera"
    shutil.copytree(inputs_dir(trial) / TRIMMED_DIR.name, tessera_copy)

    target = kernel_path(kernel) / "impl"
    if any(path.parent == target for path in files):
        # A partial write grant must not supply missing helpers from the solution.
        shutil.rmtree(results_dir / target)

    for path in files:
        if path != Path(SWEEP_FILE):
            dest = results_dir / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(submission / "files" / path, dest)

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


def kernel_limits(task: Task) -> dict[str, float]:
    limits = {"ii": task.fixed_params.get("ii"), "cycles": task.max_latency_cycles, "area": task.max_area}
    return {name: value for name, value in limits.items() if value is not None}


def group_winners(task: Task, tessera_dir: Path, *options: str) -> list[str]:
    """
    Tessera selects one winner per kernel_key group that has a qualifying design.
    """
    rule = ["--best", task.target[0]]
    if task.tie:
        rule += ["--tie", task.tie]
    if len(task.target) > 1:
        rule += ["--then", task.target[1]]

    limits = kernel_limits(task)
    flags = []
    for name, value in limits.items():
        flags += [f"--max-{name}", str(value)]

    try:
        rows = analyze(task.kernel, tessera_dir, *rule, *flags, *options)
    except subprocess.CalledProcessError as error:
        unsupported = any(f"No such option: --max-{name}" in error.stderr for name in limits)
        if task.max_area is not None or not unsupported:
            raise

        # Saved runs can contain an older Tessera that only supports exact matches.
        rows = analyze(task.kernel, tessera_dir, *options)
        for name, limit in limits.items():
            column = "achieved_ii" if name == "ii" else "cycles"
            minimum = 1 if name == "ii" else 0
            observed = (row.get(column) for row in rows)
            values = {v for v in observed if v is not None and minimum <= v <= limit}
            if not values:
                return []
            rule += ["--where", f"{column}={','.join(map(str, sorted(values)))}"]
        rows = analyze(task.kernel, tessera_dir, *rule, *options)

    return [row["design"] for row in rows]


def best_design(task: Task, tessera_dir: Path, *options: str) -> Optional[str]:
    """
    Select a trial winner only when all eligible designs belong to one group.
    """
    winners = group_winners(task, tessera_dir, *options)
    if len(winners) > 1:
        logger.warning("Cannot rank %d functional groups together", len(winners))
    return winners[0] if len(winners) == 1 else None


def read_score(task: Task, tessera_copy: Path, results_dir: Path, record: dict) -> Score:
    """
    Read the results that build left in tessera_copy. Save the row of each design in results_dir.
    """
    log = (results_dir / "run.log").read_text(errors="replace")

    errors = [f"{field}: {message}" if field else value or error
              for field, message, value, error in VALIDATION_ERROR.findall(log)]
    if record.get("ok") is False and "flags" not in record:
        return Score(status="rejected", violations=errors or ["Check the kernel declaration, header and sweep."])

    rows = analyze(task.kernel, tessera_copy)
    (results_dir / "designs.json").write_text(json.dumps(rows, indent=2))
    if not rows and errors:
        return Score(status="rejected", violations=errors)
    if not rows:
        logger.warning("Tessera stopped before it built a design. See %s", results_dir / "run.log")
        return Score(status="error")

    winners = group_winners(task, tessera_copy)
    score = Score(
        status="ok" if winners else "failed",
        designs={row.pop("design"): row for row in rows},
        warnings=SWEEP_WARNING.findall(log),
        designs_skipped=len(record.get("skipped", [])),
    )
    if len(winners) == 1:
        score.best = winners[0]
    elif len(winners) > 1:
        path = tessera_copy / kernel_path(task.kernel).relative_to("tessera") / "kernel.yaml"
        keys = read_yaml(path)["kernel_key"]
        score.status = "rejected"
        score.violations.append(
            f"Tessera found {len(winners)} group winners for kernel_key {keys}. "
            "Submit one operation. Keep architecture choices in design_key only. "
            "If kernel.yaml is read-only, sweep one combination of kernel_key values."
        )
    elif limits := kernel_limits(task):
        settings = ", ".join(f"{name} <= {value}" for name, value in limits.items())
        score.warnings.append(f"No correct design qualified with these limits: {settings}.")
    return score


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
