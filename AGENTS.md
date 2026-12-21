# Working on Mason

Read [README.md](README.md) for setup, commands and the project layout.

## Code

- Keep the CLI in `mason/__main__.py` and trial coordination in `mason/core.py`.
- Group related code under `models/`, `agents/` and `grading/` inside `mason/`.
- Prefer simple functions. Separate steps with blank lines and explain only non-obvious decisions.
- Treat `tessera/` as a pinned dependency. Make Tessera changes in its own repository.

## Trial inputs

- Put shared trial instructions in [kb/guide.md](kb/guide.md) and role prompts in `prompts/`.
- Use the task’s explicit file grants for both sandbox mounts and submission staging.
- Keep credentials, proprietary manuals and trial outputs out of Git.

## Checks

Use the project’s `.venv`. Check CLI help and load both example tasks after changes to commands or configuration.
Run temporary tests in `/tmp`.
