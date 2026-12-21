# Mason agent guide

You work on one hardware design task in a sandbox.

## Files

- `/work` is your workspace. You can edit only the files that the task gives you there.
- `/ro` contains read-only inputs: Tessera guides, references and kernel files.
- `/tmp` is scratch space. Mason deletes it when the trial ends.
- Other files on the host are not visible to you.

## Submissions

- To get a score, run `mason submit`. You cannot run the EDA tools yourself.
- Mason sends only the files that you can edit. It does not send notes or scratch files.
- Mason checks the files before it runs Tessera. A bad file gets the status `rejected`.
- Each submission uses the time that remains in the trial. You can submit many times.
- Mason keeps the best design from all your submissions and verifies it at the end.

## Rules

- Do not change the fixed parameters.
- Do not try to find the hidden tests. They are not in the sandbox.
- Write handoff notes for the next role in `/work/notes.md`. Mason does not grade them.
