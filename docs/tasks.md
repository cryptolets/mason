# Defining a task

## Choose a kernel, agents and workflows

A task file names a Tessera kernel, the agents, the workflows, the parameters, the target and the deadline. File access controls what the agent can edit. `implementation` selects the initial HLS headers.

| File | The agent edits | Target |
|---|---|---|
| `tasks/mod_add_latency.yaml` | The same as `mod_mul_latency.yaml`, for a smaller kernel that builds in minutes | `[latency, area]` |
| `tasks/mod_mul_latency.yaml` | `sweep.yaml`, inside the limits of `var_params` and `var_flags` | `[latency, area]` |
| `tasks/mod_mul_reimpl.yaml` | The HLS headers and `kernel.yaml` of the target and new children | `[area, latency]` with `tie: 3%` |
| `tasks/mod_add_optimize.yaml` | The existing adder, tuning the sweep only to meet constraints | `[latency, area]` |
| `tasks/mod_add_optimize_dse.yaml` | The existing adder and permitted sweep settings | `[latency, area]` |

The optional `instructions` field gives every role the same task guidance in `/ro/task.yaml`. Mason saves the task at the start of the run. The same file grants and limits apply after a restart.

## Choose the Tessera stage for scoring

TODO

## Define fixed and variable parameters

TODO

## Choose target metrics and tie breakers

Mason minimizes the first target metric. The second metric breaks ties. The `deadline` is in whole minutes.

You can also limit which designs qualify. This example minimizes latency for designs that accept a new input every cycle, take at most 16 cycles and fit within 60,000 µm².

```yaml
target: [latency, area]
fixed_params:
  ii: 1
max_latency_cycles: 16
max_area: 60000
```

Each limit is optional. Tessera checks the achieved II, the top-level cycle count and the area in µm². It uses synthesis area when available and HLS estimates otherwise. A design must report a value at or below each limit. Mason checks the limits again during final verification.

## Combine file policies and task grants

The `file_access` section selects the files that the agent can see and edit.

```yaml
file_access:
  policy: [common, impl]          # files in policies/
  read_only: [tessera/reference/field.py]
```

Each policy in `policies/` grants `read_only` and `read_write` paths. `{kernel}` is the kernel folder in Tessera, and `{sweep}` is the trial sweep. Paths that start with `tessera/` use the trimmed copy. Paths that start with `vendor/` use the local manuals in `kb/vendor/`. Mason mounts the task file and the approved files under `/ro` and prepares editable files under `/work`. Files that no grant lists are not visible.

## Sweep optimization example

TODO

## HLS implementation example with a Python reference

With the `impl` policy, each trial starts with a header from `tessera new` by default (`implementation: template`). With `implementation: existing`, each trial gets a private copy of the writable target headers from the saved run inputs. The task must grant write access to the main header. A grant for `{kernel}/impl/*.h` also lets the agent add or remove helpers.

The `impl` policy supplies the original `kernel.yaml` in both cases. The agent can change `params`, `design_key` and `kernel_key` in the declaration. The agent can create a child kernel with `mason new l0_helper`. It can add helper headers under `impl/` in the parent and each new child. Existing children are read-only.

By default, [the implementation example](../tasks/mod_mul_reimpl.yaml) uses the fixed sweep from the task. To let the agent submit code and a sweep together, add `read_write: ["{sweep}"]` under `file_access`. Use `var_params` and `var_flags` for the choices that the task allows. For example, remove `base_mul_width` from `fixed_params`. Add `base_mul_width: [32, 63]` under `var_params`. The agent can then submit these settings in `/work/sweep.yaml`.

```yaml
sweep:
  base_mul_width: [32, 63]
```

Children run inline by default. In the task, list required blackboxes under `fixed_flags` and optional ones under `var_flags`. For example, the parent below always builds `l1_mod_mul` separately when it uses it. The agent decides how to build `l0_int_add`.

```yaml
fixed_flags:
  blackbox: {l2_parent: [l1_mod_mul]}
var_flags:
  blackbox: {l2_parent: [l0_int_add]}
```

With sweep access, the agent lists its choices in `flags.blackbox`. Mason adds the required children. New children need no entry in the task. If only `fixed_flags` defines `blackbox`, the list is locked. Mason sets `flags.skip_tests` only for new children that the sweep selects for separate builds. The target's private tests cover the complete design. Child timing checks and tests for existing kernels still apply.
