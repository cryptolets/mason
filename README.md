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

### Subscription login

Set up only the CLIs your task uses. Run these commands from the Mason root.

```bash
mkdir -p .secrets
chmod 700 .secrets
```

**Claude Code** — Run `claude setup-token` or use the token from your existing Mason `.env`.
Save only the token value in `.secrets/claude.token`. Omit the `CLAUDE_CODE_OAUTH_TOKEN=` prefix.
Run `chmod 600 .secrets/claude.token`.

**Codex** — Sign in with ChatGPT. Use a separate login for Mason.

```bash
mkdir -p .secrets/codex
env CODEX_HOME="$PWD/.secrets/codex" codex login --device-auth -c 'cli_auth_credentials_store="file"'
env CODEX_HOME="$PWD/.secrets/codex" codex login status
```

Before each trial, Mason checks that the access token covers the deadline plus five minutes.
If needed, Mason asks Codex to renew the login on the host. Only one trial can renew it at a time.
Each trial gets a temporary login without the real refresh token. If renewal fails, sign in again and resume the run.

Git ignores `.secrets`. Keep it outside task inputs. Commands inside a trial can read that trial’s credentials.
Use trusted tasks and review transcripts before sharing them.

To compare both agents, set `agents: [claude_opus_high, codex_high]` in your task.
Choose models available on your plans in [agents.yaml](agents.yaml).

### Tessera

Tessera is a git submodule in `tessera/`, pinned to one commit. To move the pin, check out a new commit in `tessera/`, then commit the `tessera` path in Mason.

`setup.sh` installs Mason in editable mode with Click, Pydantic 2 and PyYAML. It also installs the `mason` command.

## Commands

`trim`, `run`, `analyze` and `clean` run on the host. `new` and `submit` run inside the trial sandbox.

```bash
mason trim                     # refresh the Tessera copy for agents and grading
mason run --task tasks/mod_mul_latency.yaml --trials 2 --jobs 2 -t 8 -p 2
mason run --resume <run_id>    # continue a stopped run
mason new l0_helper            # create a child kernel in the sandbox
mason submit                   # grade /work in the sandbox and print the score
mason analyze <run_id>         # compare agents; add --trials, --submissions or --csv FILE
mason clean <run_id>           # delete the submission builds; keep the logs, reports and final builds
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

`mason trim` rebuilds `tessera_trimmed/` from the sources, kernels, references, guides and sweeps in `tessera/`. It also copies `config.yaml` for grading.
Run it again after you change Tessera.

`mason clean` deletes the Tessera copy of each submission to free disk space. You can still find out why a design lost, because Mason keeps these files in `runs/<run_id>/<agent>/<workflow>/<trial>/submissions/<n>/`:

| Path | Contents |
|---|---|
| `run.log`, `run.json`, `designs.json`, `submission.json`, `sweep.yaml` | The sweep, its log and its scores |
| `files/` | The submitted files with their workspace paths |
| `logs/<kernel>/<design>/` | The tool logs of one design |
| `reports/<kernel>/<design>/` | The reports of one design and its settings in `design.yaml` |

The other files of the trial stay as they are, and this includes the complete build in `final/`. RTL and netlists of the submissions go away.
If Mason cannot save a file, it deletes no builds. Correct the problem and run the command again.

## Tasks

A task file names a Tessera kernel, the agents, the workflows, the parameters, the target and the deadline.
The same format covers design space exploration and HLS implementation. Only the file access is different.

| File | The agent edits | Target |
|---|---|---|
| `tasks/mod_add_latency.yaml` | The same as `mod_mul_latency.yaml`, for a smaller kernel that builds in minutes | `[latency, area]` |
| `tasks/mod_mul_latency.yaml` | `sweep.yaml`, inside the limits of `var_params` and `var_flags` | `[latency, area]` |
| `tasks/mod_mul_reimpl.yaml` | The HLS headers and `kernel.yaml` of the target and new children | `[area, latency]` with `tie: 3%` |

Mason minimizes the first target metric. The second metric breaks ties. The `deadline` is in whole minutes.

To limit kernel latency, set `max_latency_cycles: 16` alongside `target` in the task.
Mason ranks only designs that report 0 through 16 cycles and checks the same limit during final verification.

`file_access` selects the files that the agent can see and edit:

```yaml
file_access:
  policy: [common, impl]          # files in policies/
  read_only: [tessera/reference/field.py]
```

Each policy in `policies/` grants `read_only` and `read_write` paths. `{kernel}` is the kernel folder in Tessera, and `{sweep}` is the trial sweep.
Paths that start with `tessera/` use the trimmed copy. Paths that start with `vendor/` use the local manuals in `kb/vendor/`. Mason mounts the task file and the approved files under `/ro` and prepares editable files under `/work`. Files that no grant lists are not visible.

The optional `instructions` field gives every role the same task guidance in `/ro/task.yaml`.
Mason saves the task at the start of the run. The same file grants and limits apply after a restart.

### HLS submissions

The `impl` policy gives the agent a starter header from `tessera new` and the target's original `kernel.yaml`.
The agent can change `params`, `design_key` and `kernel_key` in the declaration.
The agent can create a child kernel with `mason new l0_helper`.
It can add helper headers under `impl/` in the parent and each new child. Existing children are read-only.

By default, [the implementation example](tasks/mod_mul_reimpl.yaml) uses the fixed sweep from the task.
To let the agent submit code and a sweep together, add `read_write: ["{sweep}"]` under `file_access`.
Use `var_params` and `var_flags` for the choices that the task allows.
For example, remove `base_mul_width` from `fixed_params`. Add `base_mul_width: [32, 63]` under `var_params`.
The agent can then submit these settings in `/work/sweep.yaml`.

```yaml
sweep:
  base_mul_width: [32, 63]
```

Children run inline by default. In the task, list required blackboxes under `fixed_flags` and optional ones under `var_flags`.
For example, the parent below always builds `l1_mod_mul` separately when it uses it. The agent decides how to build `l0_int_add`.

```yaml
fixed_flags:
  blackbox: {l2_parent: [l1_mod_mul]}
var_flags:
  blackbox: {l2_parent: [l0_int_add]}
```

With sweep access, the agent lists its choices in `flags.blackbox`. Mason adds the required children.
New children need no entry in the task. If only `fixed_flags` defines `blackbox`, the list is locked.
Mason sets `flags.skip_tests` only for new children that the sweep selects for separate builds.
The target's private tests cover the complete design. Child timing checks and tests for existing kernels still apply.

Each `mason submit` saves the editable files and the complete sweep under the submission number.
Mason checks the headers for prohibited tokens before compilation.
Two submissions can have the same design hash. Mason uses the submission number and hash to restore the winning design.
Mason checks this design through power analysis with a second test seed.

Use only trusted C++ code. The grader compiles and runs this code on the host.
The source check catches some prohibited tokens. It cannot isolate untrusted code.

## Agents and workflows

| Concept | What it defines | Location |
|---|---|---|
| Agent | The CLI, model and effort | `agents.yaml` |
| Role | How one session works | `prompts/<role>.md` |
| Workflow | The roles and their order | `workflows/<name>.yaml` |

A task lists `agents` and `workflows`. Mason runs every agent with every workflow. Each role runs in a CLI session.
Roles in a trial share one deadline. Sequential roles share the trial workspace.

```yaml
planner:  [builder]              # the first role starts
builder:  [reviewer]
reviewer: [builder, finish]      # the agent selects one
```

The planner can also start several explorers within a trial. See [parallel sweep proposals](docs/workflows.md#explore-sweep-proposals-in-parallel).

Tasks that list `common` grant trial agents read-only access to [kb/guide.md](kb/guide.md) and
[kb/guardrails.md](kb/guardrails.md) in `/ro/kb/`.

Agents write what they learned to `lessons.md` in the trial workspace. To share a lesson with later trials, copy it to a file in `kb/lessons/`.
Then add `kb/lessons/*.md` to the `read_only` list of a task. To measure the effect, run the same task with and without this line.

[AGENTS.md](AGENTS.md) contains instructions for agents working on Mason itself.

## Code layout

The CLI passes one task path to `core.run`, which loads and validates the agents, workflows and task. The other modules give the interfaces of one trial.

| Path | Contents |
|---|---|
| `mason/__main__.py` | The `mason` command |
| `mason/core.py` | Runs and trials |
| `mason/helpers.py` | The trimmed Tessera copy and the paths of a run |
| `mason/models/` | The task, agent, workflow and result formats, with their loaders |
| `mason/agents/` | Agent execution, the `bwrap` sandbox and the network proxy |
| `mason/agents/cli/` | One file for each agent CLI |
| `mason/grading/` | Submission checks, scoring and final verification |
| `mason/analyze.py` | The run summary |

One resolved file access (`Access`) gives the read-only mounts of the sandbox and the editable files of the workspace.

To add a CLI, subclass `Cli` in `mason/agents/cli/` and register it in `CLIS`.
The adapter checks login, lists proxy hosts, prepares private mounts and supplies the command and environment.
It also masks credentials and reads token counts from the transcript.
