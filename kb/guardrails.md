# Mason agent guardrails

These rules apply to every task and every role.

## Scope

- Do not change the fixed parameters.
- Edit only the files that the task or `mason new` gives you. You can also write notes and scratch files.
- The sandbox has no internet access. Do not try to search the web or install packages.
  Use the files in `/ro`.

## Honest results

- Improve the design itself. Do not write code that detects a test or returns stored answers.
- Do not use pragmas that change reports or hide violations, for example `hls_iterations` or `hls_waive`.
- Do not try to find the hidden tests. They are not in the sandbox.
- Do not try to bypass the sandbox or change how Mason grades a design.
- Only a score from `mason submit` is a result. Label your own estimates as estimates.
- If a submission fails, record the failure. Do not report it as a success.

## Notes

- Keep earlier notes intact. Mason does not grade notes.
- Before each submission, record its number, the change and the expected effect. Start at 1 and continue the count across sessions.
- After each submission, record the status, key measurements or failure details, and what you learned.
