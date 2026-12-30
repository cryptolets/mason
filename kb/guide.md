# Mason agent guide

You work on one hardware design task in a sandbox.

## Start here

1. Read your task in `/ro/task.yaml`.
2. Read the rules in `/ro/kb/guardrails.md`. Obey them during the full trial.
3. If `/ro/kb/lessons` is available, read the files that apply to your kernel.

## Files

- `/work` is your workspace. Edit only the design files that the task or `mason new` gives you.
- `/ro` contains read-only inputs: Tessera guides, references and kernel files.
- `/feedback` contains read-only feedback for your trial.
- `/output` is your private directory for files that later stages need.
- `/outputs/<session>` contains read-only files from earlier stages.
- `/tmp` is scratch space. Mason deletes it when the trial ends.
- Other files on the host are not visible to you.

## Sharing work

Read any relevant notes in `/work/notes.md` and earlier sessions’ files in `/outputs/<session>/`. If you build on an earlier idea, cite its session name so others can trace the result.

Sequential sessions share `/work`. Append your decisions and evidence to `/work/notes.md`. If you run as a parallel worker, your copy of `/work` is temporary. Save your notes in `/output/notes.md` and any files needed later under `/output`. Later sessions can read them once the parallel step ends.

## Task

`/ro/task.yaml` describes your task:

- `kernel` is the hardware design that you work on.
- `instructions` gives optional guidance for this task. Follow it within the task's file permissions and fixed settings.
- `target` lists the metrics to minimize. The first metric is the most important. The second metric breaks ties.
- If `tie` is set, designs that are this close on the first metric are equal.
- `fixed_params` and `fixed_flags` are settings that you cannot change.
- If the task sets `fixed_params.ii`, the kernel must accept a new input at least once every `ii` cycles.
  If `achieved_ii` is missing or exceeds the limit, the design cannot win.
- If the task sets `max_latency_cycles`, the top-level kernel must report `cycles` at or below this limit.
- If the task sets `max_area`, the kernel area must fit within this limit in µm². Tessera uses synthesis area when available and HLS estimates otherwise.
- `var_params` and `var_flags` give the limits for the settings that you can select in `/work/sweep.yaml`.
- `deadline` is the time in minutes for the full trial. Your prompt gives the time that is left.

The other fields are settings for Mason.

## HLS implementations

Start with `/work/tessera/kernels/<level>/<kernel>/impl/<kernel>_impl.h`.
With `implementation: existing`, you get a private copy of the writable headers.
If you can edit `/work/sweep.yaml`, supply valid initial settings first. Otherwise, Mason supplies the fixed settings.
If your role can submit, measure the original design with `mason submit` before you edit the code.

For a new implementation, the default `template` gives you an example interface from `tessera new`.
Adapt the template parameters and `run()` ports to your task.
See `/ro/tessera/docs/writing-kernels.md` for the header format.

If you have submission permission, use `mason new l0_helper` to create a child kernel.
With a write grant for `{kernel}/impl/*.h`, you can add or remove helper headers. Keep the main header.
Each new child also accepts helper headers under `impl/`.
Include the child header in the parent. The target's tests cover the complete design.
Existing children are read-only. To try a different implementation, create a new child with a different name.

If `kernel.yaml` is editable, change only `params`, `design_key` and `kernel_key`. If the task has no `{sweep}` grant, Mason uses the fixed task settings. Otherwise, you can submit new headers and sweep settings together.

When several architectures compute the same operation, consider selecting between them with a compile-time parameter. For example, use `if constexpr` to select the implementation. If you add a selector, declare it in the target kernel’s `params`. Include it in `design_key` and leave it out of `kernel_key`. With sweep access, you can compare the alternatives in one submission.

## Sweep settings

If your task lets you edit `/work/sweep.yaml`, use it for submissions. To share proposed settings, write `/output/sweep.yaml`. Both files use two blocks.

- `sweep` holds parameters from `var_params` and any new parameters you declare in the target kernel. Give a list of values for each parameter.
- `flags` holds the flags from `var_flags`. Give one value for each flag. It applies to the full submission.

You can also sweep Catapult directives under `sweep.catapult`. The task can omit them from `var_params`.
If you have access to `/ro/tessera/tessera/tcl/catapult/directives.yaml`, see that file for supported names and values.

The task gives one of these limits for each setting:

| Limit | What you can write |
|---|---|
| A list | Values from the list. This setting is necessary. |
| `min` and `max` | Numbers in this range. This setting is optional. |
| A map | Entries for the names in the map. This setting is optional. |

A child kernel is inline by default. You need sweep access to request a separate build.
Mason includes all children in `fixed_flags.blackbox`. If only `fixed_flags` defines `blackbox`, you cannot change the list.
Otherwise, list your choices under each parent in `flags.blackbox`. You can select new children and existing children from `var_flags.blackbox`.
Mason sets `flags.skip_tests` and reports new children in separate builds as unverified.
These children have no standalone tests.

If you use `blackbox`, you can also set how the parent and the child divide the clock period.
Do not use the example values as a recommendation:

```yaml
sweep:
  catapult:
    parent: {DESIGN_GOAL: [area, latency]}
  dep_period_ratio: [1.0]
  dep_io_ratio: [0.1, 0.2]
  deps:
    child_a: {io_delay: [0.1]}
flags:
  blackbox: {parent: [child_a, child_b]}
```

- `dep_period_ratio` multiplied by the parent period gives the child period.
- `dep_io_ratio` multiplied by the child period gives the time that stays for the parent at each child port.
- `deps` sets `period` and `io_delay` for one child in ns. These values replace the ratios.
- `bb_syn_metrics: true` uses the area and delay of the child after synthesis. `false` uses the HLS estimates.

`/ro/tessera/docs/sweeps.md` gives more information.

## Submissions

Only sessions with submission permission can run `mason submit`. Keep scratch files in `/tmp`.
Mason checks each submitted header for prohibited tokens, including tokens in comments and strings.
If Mason rejects the files, correct each reported problem and run `mason submit` again.

Each task covers one operation. Mason rejects a submission if Tessera selects winners from multiple `kernel_key` groups.

If you can edit `kernel.yaml`, keep only parameters that change the operation in `kernel_key`. If the file is read-only, use one combination of `kernel_key` values.

- If your role can submit, run `mason submit` to get a score. You cannot run the EDA tools yourself.
- Mason sends only the files that you can edit. It does not send notes or scratch files.
- `mason submit` waits until the score is ready. This can take hours. Do not stop it.
- One submission evaluates one set of source files. You can sweep several configurations together and get their results in one reply. For separate source versions, submit each version in turn.
- Each submission uses the time that remains in the trial. You can submit many times.
- Mason keeps the best design from all your submissions and verifies it at the end.

The score has these fields:

| Field | Meaning |
|---|---|
| `status` | `ok` means one group has a winner. `failed` means no design qualified. For `rejected`, check `violations`. An `error` means Tessera stopped. |
| `warnings` | Unverified children, settings that had no effect, skipped combinations and the active limits when no design qualifies |
| `designs` | The parameters and metrics of each design. If a design failed, `failed` gives the stage. |
| `best` | The best design in this submission |
| `designs_skipped` | The number of designs that did not start before the deadline |

After a build, look in `/feedback/<submission>/<kernel>/` for the target or a child kernel.
Use `designs.json` to compare designs. Open the design’s hash directory for more detail.

| Path | What to look for |
|---|---|
| `design.yaml`, `status.yaml` | Design settings and stage results |
| `package/manifest.yaml` | Child designs, ports and measurements |
| `logs/` | Catapult, RTL simulation and DC messages, including expected and actual outputs |
| `reports/metrics.csv`, `reports/ccore.rpt` | HLS estimates and component costs |
| `reports/dc/timing_summary.json` | Timing across synthesis passes |
| `reports/dc/pass_<N>/` | Timing paths, area by module, resources, power and quality of results |

The files depend on which stages ran. Mason copies YAML, CSV and timing summaries unchanged.
In logs and text reports, `[REDACTED]` marks hidden information.
All roles in your trial can read earlier submissions. Tasks with `metrics_only: true` publish no files.

## Lessons

Before you stop, write what you learned to `/work/lessons.md`.
For each lesson, name the kernel and the scores that support it.
