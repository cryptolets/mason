"""
Mason runs trim, run, analyze and clean on the host. It runs new, submit and forward in the sandbox.
"""
import logging
import sys
from pathlib import Path

import click

from mason import core, helpers
from mason.agents import forward as forwarder
from mason.analyze import analyze as summarize
from mason.const import LOG_FORMAT, SANDBOX_WORK
from mason.grading import server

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
@click.option('--threads', '-t', default=8, show_default=True, type=click.IntRange(min=1),
              help='Threads for the whole run. Each Tessera call gets threads // jobs.')
@click.option('--threads-per-process', '-p', 'procs', default=1, show_default=True, type=click.IntRange(min=1),
              help='Threads per tool process, passed to Tessera unchanged.')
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
@click.argument("kernel")
def new(kernel):
    """
    Sandbox: create a child kernel.

    For example, run mason new l0_helper.
    """
    try:
        files = server.request(child=kernel)
        for name, content in files.items():
            path = SANDBOX_WORK / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x") as dest:
                dest.write(content)
            click.echo(path)
    except (OSError, ValueError) as error:
        raise click.ClickException(str(error)) from error


@app.command()
def submit():
    """
    Sandbox: grade the workspace and print a score.

    Mason grades one submission at a time with the minutes left in the trial.
    """
    try:
        click.echo(server.request().model_dump_json(indent=2))
    except ValueError as e:
        raise click.ClickException(str(e)) from e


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
@click.option('--trials', is_flag=True, help='One row for each trial.')
@click.option('--submissions', is_flag=True, help='One row for each submission.')
@click.option('--csv', 'csv_path', type=click.Path(dir_okay=False, path_type=Path),
              help='Also write the rows to this file with full precision.')
def analyze(run_id, trials, submissions, csv_path):
    """
    Host: summarize a run by agent and workflow.

    Show success counts and the means of the target metrics, minutes and tokens. The metrics
    use verified winners only. Interrupted trials appear apart.
    """
    if trials and submissions:
        raise click.UsageError("give --trials or --submissions, not both")

    view = "trial" if trials else "submission" if submissions else "group"
    try:
        click.echo(summarize(run_id, view, csv_path))
    except ValueError as e:
        raise click.ClickException(str(e)) from e


@app.command()
@click.argument('run_id')
def clean(run_id):
    """
    Host: delete the submission builds of a run to free disk space.

    Keep the submitted files, scores, transcripts and final builds. For each design, keep
    the logs, reports and design.yaml. Make sure that the run is not active.
    """
    try:
        count = helpers.clean(run_id)
    except (OSError, ValueError) as e:
        raise click.ClickException(str(e)) from e
    click.echo(f"Deleted {count} builds from run {run_id}")


def main():
    # The commands are interfaces only in this release; say so instead of a traceback
    try:
        app()
    except NotImplementedError:
        sys.exit("Error: this command is not available in this release. "
                 "See 'Planned features' in README.md.")


if __name__ == "__main__":
    main()
