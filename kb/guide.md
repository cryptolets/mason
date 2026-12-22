# Mason agent guide

You work on one hardware design task in a sandbox.

## Start here

1. Read your task in `/ro/task.yaml`.
2. Read the rules in `/ro/kb/guardrails.md`. Obey them during the full trial.
3. If `/ro/kb/lessons` is available, read the files that apply to your kernel.

## Files

- `/work` is your workspace. You can edit only the files that the task gives you there.
- `/ro` contains read-only inputs: Tessera guides, references and kernel files.
- `/tmp` is scratch space. Mason deletes it when the trial ends.
- Other files on the host are not visible to you.

## Task

`/ro/task.yaml` describes your task:

- `kernel` is the hardware design that you work on.
- `target` lists the metrics to minimize. The first metric is the most important. The second metric breaks ties.
- If `tie` is set, designs that are this close on the first metric are equal.
- `fixed_params` are values that you cannot change.
- `var_params` are the values that you can select in `/work/sweep.yaml`.
- `deadline` is the time in minutes for the full trial. Your prompt gives the time that is left.

The other fields are settings for Mason.

## Submissions

- To get a score, run `mason submit`. You cannot run the EDA tools yourself.
- Mason sends only the files that you can edit. It does not send notes or scratch files.
- Mason checks the files before it runs Tessera. A bad file gets the status `rejected`.
- Each submission uses the time that remains in the trial. You can submit many times.
- Mason keeps the best design from all your submissions and verifies it at the end.

## Lessons

Before you stop, write what you learned to `/work/lessons.md`.
For each lesson, name the kernel and the scores that support it.
