# Agents and workflows

| Concept | What it defines | Location |
|---|---|---|
| Agent | The CLI, model and effort | `agents.yaml` |
| Role | How one session works | `prompts/<role>.md` |
| Workflow | The roles and their order | `workflows/<name>.yaml` |

## Configure an agent in `agents.yaml`

To compare both agents, set `agents: [claude_opus_5_6_high, gpt_astra_6_3_high]` in your task. Choose models available on your plans in [agents.yaml](../agents.yaml).

## Write a role prompt

TODO

## Run one role with a `solo` workflow

TODO

## Connect roles in `workflows/`

A task lists `agents` and `workflows`. Mason runs every agent with every workflow. Each role runs in a CLI session. Roles in a trial share one deadline. Sequential roles share the trial workspace.

```yaml
planner:
  next: [implementer]
implementer:
  submit: true
  next: [reviewer]
reviewer:
  next: [implementer, finish]
```

## Share notes and scratch files within a trial

Tasks that list `common` grant trial agents read-only access to [kb/guide.md](../kb/guide.md) and [kb/guardrails.md](../kb/guardrails.md) in `/ro/kb/`.

Agents write what they learned to `lessons.md` in the trial workspace. To share a lesson with later trials, copy it to a file in `kb/lessons/`. Then add `kb/lessons/*.md` to the `read_only` list of a task. To measure the effect, run the same task with and without this line.

## Explore sweep proposals in parallel

The planner can also start several explorers within a trial. See [Parallel Explorers](../workflows/plan_explore_build_review.yaml).

## Revise a design or finish early

TODO
