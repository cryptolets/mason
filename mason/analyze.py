"""
Summarize a run from its saved results: per agent and workflow, per trial or per submission.
"""
import csv
from itertools import groupby
from pathlib import Path
from statistics import mean, stdev
from typing import Any, Literal, Optional

import yaml

from mason.const import RUNS_DIR, TASK_COPY, TRIMMED_DIR
from mason.grading.tessera import best_design
from mason.helpers import inputs_dir
from mason.models.base import read_yaml
from mason.models.results import Submission, TrialResult, load_summary
from mason.models.task import Task

# Tessera's columns for each metric in display order: from synthesis first, then the estimate
COLUMNS = {
    "period": ("period",),
    "cycles": ("cycles",),
    "latency": ("latency",),
    "area": ("area_dc (um^2)", "area (um^2)"),
    "power": ("power (uW)", "power_dc (uW)"),
}
TEXT_COLUMNS = {"agent", "workflow", "outcome", "status"}
# Table headers that differ from the column name in the CSV
HEADERS = {
    "period": "period (ns)", "latency": "latency (ns)", "area": "area (um^2)", "power": "power (uW)",
    "minutes": "time", "minute": "start",
}


def measured(design: dict[str, Any], metric: str) -> Optional[float]:
    """
    Return the value that Tessera ranks a design by, or None if there is none.
    """
    columns = COLUMNS[metric]
    # The latency of a design without cycles is its delay.
    if metric == "latency" and not design.get("cycles"):
        columns = ("delay_dc", "latency")
    return next((design[name] for name in columns if design.get(name) is not None), None)


def shown_metrics(task: Task) -> list[str]:
    return [metric for metric in COLUMNS if metric in ("period", "cycles", *task.target)]


def trial_rows(run_dir: Path, task: Task) -> list[dict]:
    """
    Return one row for each trial. Only a verified trial has metrics.
    """
    lines = (run_dir / "results.jsonl").read_text().splitlines()
    results = [TrialResult.model_validate_json(line) for line in lines]
    rows = []
    for result in sorted(results, key=lambda r: (r.agent, r.workflow, r.trial)):
        design = result.winner.final_metrics if result.outcome == "verified" else {}
        rows.append({
            "agent": result.agent, "workflow": result.workflow, "trial": result.trial, "outcome": result.outcome,
            **{metric: measured(design, metric) for metric in shown_metrics(task)},
            "submissions": result.submissions, "minutes": result.minutes, "tokens": result.tokens.total,
        })
    return rows


def group_rows(trials: list[dict], task: Task) -> list[dict]:
    """
    Return one row for each agent and workflow. The means leave out interrupted trials.
    """
    rows = []
    for (agent, workflow), group in groupby(trials, key=lambda row: (row["agent"], row["workflow"])):
        group = list(group)
        finished = [row for row in group if row["outcome"] != "interrupted"]
        row = {
            "agent": agent, "workflow": workflow,
            "verified": sum(row["outcome"] == "verified" for row in finished), "finished": len(finished),
            "interrupted": len(group) - len(finished),
        }

        metrics = shown_metrics(task)
        for name in (*metrics, "minutes", "tokens"):
            values = [trial[name] for trial in finished if trial[name] is not None]
            row[name] = mean(values) if values else None
            if name in metrics:
                row[f"{name}_sd"] = stdev(values) if len(values) > 1 else None
        rows.append(row)
    return rows


def best_submission(trial_dir: Path, task: Task) -> Optional[int]:
    """
    Return the index of the winning submission, or of the best one so far if the trial still runs.
    """
    summary = load_summary(trial_dir)
    if summary:
        return summary.winner.submission if summary.winner else None

    designs = trial_dir / "designs"
    if not designs.is_dir():
        return None
    best = best_design(task, inputs_dir(trial_dir) / TRIMMED_DIR.name, "--build", str(designs))
    return int(best.split("-", 1)[0]) if best else None


def submission_rows(run_dir: Path, task: Task) -> list[dict]:
    """
    Return one row for each submission with its best design. Trials that still run are included.
    """
    rows = []
    for trial_dir in run_dir.glob("*/*/*"):
        agent, workflow, trial = trial_dir.parts[-3:]
        if not trial.isdigit():  # inputs, or an old attempt that resume renamed
            continue

        winner = best_submission(trial_dir, task)
        for path in trial_dir.glob("submissions/*/submission.json"):
            submission = Submission.model_validate_json(path.read_text())
            score = submission.score
            design = score.designs[score.best] if score.best else {}
            rows.append({
                "agent": agent, "workflow": workflow, "trial": int(trial),
                "submission": submission.index, "winner": submission.index == winner,
                "minute": task.deadline - submission.minutes_left, "status": score.status,
                "designs": len(score.designs),
                **{metric: measured(design, metric) for metric in shown_metrics(task)},
            })
    return sorted(rows, key=lambda row: (row["agent"], row["workflow"], row["trial"], row["submission"]))


def show(name: str, value: Any) -> str:
    if value is None:
        return ""
    if name == "tokens":
        return f"{value / 1e6:.3f}M"
    if name == "minutes":
        seconds = round(value * 60)
        return f"{seconds // 3600}h {seconds // 60 % 60:02}m {seconds % 60:02}s"
    if name == "minute":  # Mason saves only whole minutes
        return f"{value // 60}h {value % 60:02}m"
    if isinstance(value, float) and value >= 100:
        return f"{value:.0f}"
    return f"{value:.2f}" if isinstance(value, float) else str(value)


def table(rows: list[dict]) -> str:
    """
    Return the rows as aligned text, with numbers on the right.
    Related columns become one: 3/4, 4.00 ± 0.20 and * 4.
    """
    lines = []
    for row in rows:
        cells = {name: show(name, value) for name, value in row.items()}
        if "finished" in cells:
            cells["verified"] += "/" + cells.pop("finished")
        if "winner" in cells:
            del cells["winner"]
            if row["winner"]:
                cells["submission"] = "* " + cells["submission"]
        for name in [name for name in cells if name.endswith("_sd")]:
            deviation = cells.pop(name)
            cells[name[:-3]] += f" ± {deviation}" if deviation else ""
        lines.append(cells)

    widths = {name: max(len(HEADERS.get(name, name)), *(len(cells[name]) for cells in lines)) for name in lines[0]}
    header = " | ".join(HEADERS.get(name, name).ljust(width) for name, width in widths.items())
    rule = "-+-".join("-" * width for width in widths.values())
    body = [" | ".join(cells[name].ljust(width) if name in TEXT_COLUMNS else cells[name].rjust(width)
                       for name, width in widths.items()) for cells in lines]
    return "\n".join([header, rule, *body])


def write_csv(rows: list[dict], path: Path) -> None:
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def analyze(run_id: str, view: Literal["group", "trial", "submission"], csv_path: Optional[Path]) -> str:
    """
    Return one view of a run as a table. With csv_path, also write its rows there with full precision.
    """
    run_dir = RUNS_DIR / run_id
    if not run_dir.is_dir():
        raise ValueError(f"unknown run: {run_id}")
    task = Task.model_validate(read_yaml(run_dir / TASK_COPY))

    if view == "submission":
        rows = submission_rows(run_dir, task)
    else:
        rows = trial_rows(run_dir, task)
        if view == "group":
            rows = group_rows(rows, task)

    if not rows:
        return f"Run {run_id} has no results yet"
    if csv_path:
        write_csv(rows, csv_path)

    name = yaml.safe_load((run_dir / "config.yaml").read_text())["task"]
    target = " then ".join(task.target)
    return f"Task {name}, minimize {target}\n\n{table(rows)}"
