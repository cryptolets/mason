# Mason: An Agentic Framework for Hardware Design

Mason provides a sandboxed environment for running AI agents on hardware design tasks. Mason enables us to experiment with different agents and workflows in a controlled, scientific manner. If we let agents run wild and judge their own work, we risk ending up with designs we can’t trust. In hardware design, that’s a risk we can’t afford. Mason independently checks each submission using the same private tests and deterministic pass criteria across trials.

A **task** defines the kernel, the files agents can change, and the design objective. Our main focus is cryptographic hardware, although Mason can be used for general hardware design. For example, agents can minimize the latency of a modular adder at a fixed clock period. They can write C++ for high-level synthesis (HLS), tune design parameters, or do both.

Mason runs an independent **trial** for each combination of agent and workflow. Agents can make several **submissions**, each with one or more designs. [Tessera](tessera/) generates RTL, runs private tests, and reports hardware metrics that agents use to refine their designs. Mason rebuilds each trial’s best design in a fresh copy of Tessera. It runs the full flow through power analysis with a second set of private tests.

[![Mason runs independent trials, grades submissions with Tessera, and verifies each trial winner](docs/figures/mason_flow_detailed.svg)](docs/grading.md)

## Install

### Prerequisites

| Requirement | Role |
|---|---|
| Linux with Bubblewrap (`bwrap`) | Isolates agent sessions |
| Python 3.9 or later with `venv` | Runs Mason and Tessera |
| Codex or Claude Code with a subscription | Runs the model selected in the task |
| [Tessera](tessera/) tools and cell library | Provides HLS, simulation, synthesis, and power analysis |

### Setup

Use `git clone --recursive` to include the Tessera submodule. From the Mason repository root, install both commands and create the local Tessera configuration.

```sh
bash setup.sh
source .venv/bin/activate
cp tessera/config.yaml.tmpl tessera/config.yaml
```

Set the tool paths and cell library in `tessera/config.yaml`. The example below uses Codex. Sign in with a separate login for Mason.

```sh
mkdir -p .secrets/codex
chmod 700 .secrets
env CODEX_HOME="$PWD/.secrets/codex" codex login --device-auth -c 'cli_auth_credentials_store="file"'
```

For Claude Code, see [Subscription login](docs/usage.md#sign-in-and-run-a-subscription-agent). Use trusted tasks and code. The grader compiles and runs submitted C++ on the host. Commands inside a trial can read that trial’s credentials.

## Quick Start

The [modular adder task](tasks/mod_add_latency.yaml) gives agents 30 minutes to tune the sweep for `l1_mod_add`. The 254-bit adder must accept an input every cycle at a clock period of 1 ns. Mason ranks eligible designs by latency and uses area to break ties.

### Run a trial

Match `tech_type` in the task to the technology name in `tessera/config.yaml`. Select a preset from [agents.yaml](agents.yaml) that your subscription supports. The example uses `gpt_6_2_sol_high`.

```sh
mason trim
mason run --task tasks/mod_add_latency.yaml
```

The `trim` command prepares a lightweight copy of Tessera for new runs. Repeat it after you change Tessera or its configuration. The `run` command prints the run ID and saves the trial under `runs/<run_id>/`.

### Monitor and analyze results

Replace `<run_id>` with the ID from the terminal. Inspect submissions during the search. After the trial ends, check its outcome.

```sh
mason analyze <run_id> --submissions
mason analyze <run_id> --trials
```

A submission with status `ok` contains an eligible design. A trial with outcome `verified` passed the final rebuild and tests. Final verification can continue past the search deadline.

## Compare workflows

A **workflow** defines which roles take part in a trial and how they share the work. Mason includes [solo and multi-agent workflows](workflows/). You can define your own workflows in YAML, reuse existing roles, or add new roles by writing [prompts in Markdown](prompts/).

The three examples below show different ways to explore design ideas. In the [Simple workflow](workflows/plan_build_review.yaml), the planner sends a plan directly to the implementer. [One Explorer](workflows/plan_one_explorer.yaml) adds a session to develop the plan. The modular adder example uses [Parallel Explorers](workflows/plan_explore_build_review.yaml) to develop three alternatives independently.

<p align="center">
  <a href="docs/figures/mason_workflows.svg"><img src="docs/figures/mason_workflows.svg" width="560" alt="Simple, One Explorer, and Parallel Explorers workflows with a shared implementation and review loop"></a>
</p>

To compare all three, replace the `workflows` entry in the task and repeat the run. Mason gives each workflow its own trial.

```yaml
workflows: [plan_build_review, plan_one_explorer, plan_explore_build_review]
```

## Documentation

*Note: Most of the documentation is still a work in progress.*

| Goal | Guides |
|---|---|
| Run an experiment | [Using Mason](docs/usage.md) covers login, parallel trials, resource limits, and resume. |
| Define a design problem | [Tasks](docs/tasks.md) explains file access, sweep parameters, and HLS implementations. |
| Choose how agents collaborate | [Workflows](docs/workflows.md) covers roles, prompts, and parallel exploration. |
| Understand a score | [Grading](docs/grading.md) covers submission checks and final verification. |
| Compare results | [Analyze](docs/analyze.md) covers CSV export and cleanup. |
| Extend Mason | [Architecture](docs/architecture.md) describes the code layout and agent CLI adapters. |

## Authors

Gaurav Kuwar

## Citing

TODO

## License

TODO
