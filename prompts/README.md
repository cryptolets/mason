# Mason prompts

A task selects one or more workflows. Each workflow defines which roles run, in what order and which roles can submit designs. Each role has a prompt that explains what to do, what to leave for the next role and when to stop.

## Solo workflows

In a solo workflow, one agent works on the task in a single session. The agent can submit several designs and use the results to decide what to try next. The task’s file policies determine whether the agent can edit the implementation, the sweep settings or both.

| Workflow | Prompt | Policies | Goal |
|---|---|---|---|
| `solo_new_impl_timing` | [new_impl_timing.md](solo/new_impl_timing.md) | `common, impl` | Implement a new kernel. Stop at the first pass. |
| `solo_timing_dse` | [timing_dse.md](solo/timing_dse.md) | `common, dse` | Find the first passing configuration for an existing kernel. |
| `solo_dse` | [dse.md](solo/dse.md) | `common, dse` | Optimize the sweep for an existing kernel. |
| `solo_impl` | [new_impl_optimize.md](solo/new_impl_optimize.md) | `common, impl` | Optimize the new kernel through code changes. Adjust permitted settings only to meet constraints. |
| `solo_new_impl_optimize_dse` | [new_impl_optimize_dse.md](solo/new_impl_optimize_dse.md) | `common, impl, dse` | Implement a new kernel and optimize its code and sweep together. |
| `solo_optimize` | [optimize.md](solo/optimize.md) | `common, impl, dse` | Improve the existing code. Tune the sweep only to meet constraints. |
| `solo_optimize_dse` | [optimize_dse.md](solo/optimize_dse.md) | `common, impl, dse` | Improve the existing code and sweep settings together. |

For `solo_new_impl_timing` and `solo_impl`, add the `dse` policy to allow sweep changes. A submission can include several configurations. The timing workflows stop at the first submission with `"status": "ok"`. The optimization workflows continue to look for improvements. Mason runs final verification on the winning design.

To compare the two sweep strategies on the same kernel, select both workflows in one task. Mason runs each workflow in a separate trial with the same inputs, constraints and time budget.

```yaml
file_access:
  policy: [common, dse]
workflows: [solo_timing_dse, solo_dse]
```

For `solo_optimize` and `solo_optimize_dse`, set `implementation: existing` and grant sweep access. Both workflows measure the original code first and tune settings to meet the constraints. Once a design qualifies, [solo_optimize](../tasks/mod_add_optimize.yaml) improves the code while [solo_optimize_dse](../tasks/mod_add_optimize_dse.yaml) continues to optimize both code and settings.

## Roles in multi-agent workflows

| Prompt | Responsibility |
|---|---|
| [planner.md](planner.md) | Choose the first approach and decide what the team needs to learn. |
| [explorer.md](explorer.md) | Develop a proposal or refine an earlier one. Include sweep settings where useful. |
| [implementer.md](implementer.md) | Turn the requirements or a proposal into a working implementation or sweep. |
| [reviewer.md](reviewer.md) | Compare the results and decide whether to request another build or finish. |
| [architect.md](architect.md) | Compare hardware architectures and recommend how to organize the blocks, dataflow and schedule. |
| [optimizer.md](optimizer.md) | Identify what limits the design and propose or evaluate an improvement. |
| [orchestrator.md](orchestrator.md) | Research open questions, direct the team and decide how to use the remaining time. |

Each prompt describes one job. The workflow sets the order, the available next steps and submission permissions. In [plan_build_review](../workflows/plan_build_review.yaml), the planner proposes three directions and recommends where to start. The implementer submits designs. The reviewer can request another implementation or finish the trial.

[plan_one_explorer](../workflows/plan_one_explorer.yaml) adds one exploration session before implementation. The explorer develops a proposal from the plan. The reviewer can request another implementation without repeating exploration.

In [plan_explore_build_review](../workflows/plan_explore_build_review.yaml), three explorers work in parallel. Each develops one of the planner’s directions independently.

Sequential sessions share `/work/notes.md`. Parallel workers publish files through `/output`. Later sessions read those files in `/outputs/<session>/`. The [guide](../kb/guide.md#sharing-work) explains how to pass work between sessions.

## Writing a prompt

Describe the decisions the role must make and the evidence it needs. Keep kernel names, targets and parameter limits in the task. Put shared procedures in the [guide](../kb/guide.md) and common rules in the [guardrails](../kb/guardrails.md).

Mason searches all folders under `prompts/` for `<role>.md` and ignores `README.md` files. Each role needs a unique filename. For example, [solo_impl.yaml](../workflows/solo_impl.yaml) selects `new_impl_optimize` by name. You can move [its prompt](solo/new_impl_optimize.md) to another folder under `prompts/` without editing the workflow.

At the start of each session, Mason adds the time left, submission permission, output paths and any choices for the next role.
