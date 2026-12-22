"""
The mason command. trim, run and analyze run on the host; submit and forward run in the sandbox.
"""
import logging
import sys
from pathlib import Path

import click

from mason import core, helpers
from mason.agents import forward as forwarder
from mason.analyze import analyze as summarize
from mason.const import LOG_FORMAT, SANDBOX_WORK, SUBMIT_SOCKET
from mason.grading import grader

logging.basicConfig(level=logging.INFO, format=LOG_FORMAT, datefmt="%H:%M:%S")


@click.group(context_settings={"help_option_names": ["-h", "--help"], "max_content_width": 100})
def app():
    """
    Run AI agents on hardware design tasks and grade their designs with Tessera.
    """


@app.command()
def trim():
    """
    Host: copy Tessera files for agents and grading.

    Copy local Tessera files to tessera_trimmed/. Run this again after you edit Tessera.
    """
    helpers.trim()
    click.echo("Copied Tessera files to tessera_trimmed/")


@app.command()
@click.option('--task', 'task_files', multiple=True, type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help='One task YAML file.')
@click.option('--trials', default=1, show_default=True, type=click.IntRange(min=1),
              help='Independent trials for each agent and workflow.')
@click.option('--jobs', '-j', default=1, show_default=True, type=click.IntRange(min=1),
              help='Trials that run at the same time.')
@click.option('--threads', '-t', type=click.IntRange(min=1),
              help='Threads for the whole run. Each Tessera call gets threads // jobs. [default: Tessera]')
@click.option('--threads-per-process', '-p', 'procs', type=click.IntRange(min=1),
              help='Threads per tool process, passed to Tessera unchanged. [default: Tessera]')
@click.option('--resume', 'run_id', metavar='RUN_ID',
              help='Continue a paused run. Completed trials stay; interrupted trials restart.')
@click.option('--verbose', '-v', is_flag=True, help='Show debug messages on stderr.')
def run(task_files, trials, jobs, threads, procs, run_id, verbose):
    """
    Host: run agents on one task in isolated trials.

    Run each agent with each workflow for the given number of trials. Each trial gets its own sandbox, workspace and full deadline.
    """
    if len(task_files) + bool(run_id) != 1:
        raise click.UsageError("give one --task or --resume")

    logging.getLogger().setLevel(logging.DEBUG if verbose else logging.INFO)

    try:
        if run_id:
            logging.debug("Resuming run %s", run_id)
            core.resume(run_id)
            return

        run_id = core.run(task_files[0], trials, jobs, threads, procs)
    except ValueError as e:
        raise click.ClickException(str(e)) from e

    click.echo(f"Run {run_id}")


@app.command()
@click.argument('workspace', default=str(SANDBOX_WORK), type=click.Path(path_type=Path))
def submit(workspace):
    """
    Sandbox: grade the workspace and print a score.

    Send the editable files of WORKSPACE for grading. Mason grades one submission at a time with the minutes left in the trial.
    """
    click.echo(grader.request(SUBMIT_SOCKET, workspace).model_dump_json(indent=2))


# Hidden because only Mason uses it. The options after COMMAND belong to COMMAND.
@app.command(hidden=True, context_settings={"allow_interspersed_args": False})
@click.argument('command', nargs=-1, required=True, type=click.UNPROCESSED)
def forward(command):
    """
    Sandbox: run COMMAND with network access through the Mason proxy.
    """
    sys.exit(forwarder.run(list(command)))


@app.command()
@click.argument('run_id')
@click.option('--stats', metavar='METRIC', help='Statistics of one numeric metric, for example latency.')
@click.option('--trials', is_flag=True, help='One row for each trial.')
@click.option('--submissions', is_flag=True, help='One row for each submission.')
@click.option('--where', multiple=True, metavar='KEY=VALUE', help='Keep matching rows. Repeat to combine.')
@click.option('--all-columns', is_flag=True, help='Show every column.')
@click.option('--csv', 'fmt', flag_value='csv', help='Print CSV.')
@click.option('--json', 'fmt', flag_value='json', help='Print JSON.')
def analyze(run_id, stats, trials, submissions, where, all_columns, fmt):
    """
    Host: summarize a run by task, agent and workflow.

    Show success counts, mean time in minutes and token counts. Hardware statistics
    use verified winners only. Interrupted trials appear apart.
    """
    if trials and submissions:
        raise click.UsageError("give --trials or --submissions, not both")

    rows = "trial" if trials else "submission" if submissions else "group"
    click.echo(summarize(run_id, stats, rows, list(where), all_columns, fmt or "table"))


def main():
    # The commands are interfaces only in this release; say so instead of a traceback
    try:
        app()
    except NotImplementedError:
        sys.exit("Error: this command is not available in this release. "
                 "See 'Planned features' in README.md.")


if __name__ == "__main__":
    main()
