# Mason: An Agentic Framework for Cryptographic Hardware Design

Mason runs AI agents on cryptographic hardware design tasks. Agents implement kernels, explore design choices, search design spaces, and optimize for performance, power, and area.

Mason builds on [Tessera](tessera/), which turns each candidate design into measured hardware results. Every agent attempt runs in isolation, so results are reproducible and comparable across agents, tasks, and runs.

## Setup

```bash
git clone --recursive <mason-url>
cd mason
cp <path-to>/config.yaml tessera/config.yaml
./setup.sh
```

Mason uses your Claude subscription to run agents. Create one token for Mason:

```bash
cp .env.template .env
chmod 600 .env
claude setup-token             # copy the token into .env
```

The token lasts one year and works like a password. Git ignores `.env`.

Tessera is a git submodule in `tessera/`, pinned to one commit. To move the pin, check out a new commit in `tessera/`, then commit the `tessera` path in Mason.

`setup.sh` installs Mason in editable mode with Click, Pydantic 2 and PyYAML. It also installs the `mason` command.

## Commands

`trim`, `run` and `analyze` run on the host. `submit` runs inside the trial sandbox.

```bash
mason trim                     # refresh the Tessera copy for agents and grading
mason run --task tasks/mod_mul_latency.yaml --trials 2 --jobs 2 -t 8 -p 2
mason submit                   # in the sandbox: grade /work and print the score
mason analyze <run_id> --stats latency
```

| Option | Meaning |
|---|---|
| `--task FILE` | One task YAML file per run |
| `--trials N` | Independent trials for each agent and workflow |
| `-j, --jobs N` | Trials that run at the same time |
| `-t, --threads N` | Threads for the whole run. Each Tessera call gets `N // jobs` threads. |
| `-p, --threads-per-process N` | Threads per tool process, passed to Tessera unchanged |
| `-v, --verbose` | Show debug messages on stderr for `mason run`. |

Use `mason <command> -h` to see all options.

## Tasks

A task file names a Tessera kernel, the agents, the workflows, the parameters, the target and the deadline.
The same format covers design space exploration and HLS implementation. Only the file access is different.

| File | The agent edits | Target |
|---|---|---|
| `tasks/mod_mul_latency.yaml` | `sweep.yaml`, inside the limits of `var_params` and `var_flags` | `[latency, area]` |
| `tasks/mod_mul_reimpl.yaml` | The HLS headers `impl/*.h` of the kernel | `[area, latency]` with `tie: 3%` |

Mason minimizes the first target metric. The second metric breaks ties. The `deadline` is in whole minutes.

`file_access` selects the files that the agent can see and edit:

```yaml
file_access:
  policy: [common, impl, hls]          # files in policies/
  read_only: [tessera/reference/field.py]
```

Each policy in `policies/` grants `read_only` and `read_write` paths. `{kernel}` is the kernel folder in Tessera, and `{sweep}` is the trial sweep.
Paths that start with `tessera/` use the trimmed copy. Mason mounts the task file and the approved files under `/ro` and prepares editable files under `/work`. Target headers start empty for implementation tasks. A submission sends only the read-write files. Files that no grant lists are not visible.

## Agents and workflows

| Concept | What it defines | Location |
|---|---|---|
| Agent | The CLI, model and effort | `agents.yaml` |
| Role | How one session works | `prompts/<role>.md` |
| Workflow | The roles and their order | `workflows/<name>.yaml` |

A task lists `agents` and `workflows`. Mason runs every agent with every workflow. Each role is one CLI session.
All roles of a trial share its workspace and deadline. A workflow lists each role with the roles that can follow it:

```yaml
planner:  [builder]              # the first role starts
builder:  [reviewer]
reviewer: [builder, finish]      # the agent selects one
```

Tasks that list `common` grant trial agents read-only access to [kb/guide.md](kb/guide.md) and
[kb/guardrails.md](kb/guardrails.md) in `/ro/kb/`.

Agents write what they learned to `lessons.md` in the trial workspace. To share a lesson with later trials, copy it to a file in `kb/lessons/`.
Then add `lessons` to the `policy` list of a task. To measure the effect, run the same task with and without this policy.

[AGENTS.md](AGENTS.md) contains instructions for agents working on Mason itself.

## Code layout

The CLI passes one task path to `core.run`, which loads and validates the agents, workflows and task. The other modules give the interfaces of one trial.

| Path | Contents |
|---|---|
| `mason/__main__.py` | The `mason` command |
| `mason/core.py` | Runs and trials |
| `mason/helpers.py` | Prepare a trusted Tessera copy with `trim()` |
| `mason/models/` | The task, agent, workflow and result formats, with their loaders |
| `mason/agents/` | Agent execution, the `bwrap` sandbox and the network proxy |
| `mason/agents/cli/` | One file for each agent CLI |
| `mason/grading/` | Submission checks, scoring and final verification |
| `mason/analyze.py` | The run summary |

One resolved file access (`Access`) gives the sandbox mounts and the files that a submission sends.

## Planned features

This release has the command-line help, the schemas, the public interfaces and the example files.
`mason trim` rebuilds `tessera_trimmed/` from local Tessera sources, kernels, references, guides and sweeps. It copies the grading config and skips links in source folders and packaged examples.
Run it again after you change Tessera. The `run` and `analyze` commands are still in development.
Mason can run Claude sessions in the sandbox. `mason submit` grades sweep tasks. Implementation tasks, the final verification, Codex and run analysis are not available yet.
