# Prompts

Each file tells an agent how to do one role. A workflow in `workflows/` uses the file name as the role name.

| File | Role |
|---|---|
| `solo_dse.md` | One agent that searches for the best sweep configuration |
| `solo_impl.md` | One agent that implements a kernel |
| `planner.md` | Writes a plan and does not submit |
| `explorer.md` | Proposes one sweep based on a planner assignment |
| `builder.md` | Changes the design and submits it |
| `reviewer.md` | Reviews the scores and selects the next role |

Do not name a kernel, a target or a parameter in a prompt. These values belong in the task file.

Put instructions that every role needs in one place, and do not repeat them in a prompt:

- `kb/guide.md` explains the sandbox, the task file and submissions. Each prompt points to it.
- `kb/guardrails.md` contains the rules. The guide points to it.

Mason adds the time left to each prompt. If a role can select the next role, Mason also adds the choices.
