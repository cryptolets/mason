# Analyzing results

## Find the run records and final builds

`mason clean` deletes the Tessera copy of each submission to free disk space. Mason keeps these files in `runs/<run_id>/<agent>/<workflow>/<trial>/submissions/<n>/`.

| Path | Contents |
|---|---|
| `run.log`, `run.json`, `designs.json`, `submission.json`, `sweep.yaml` | The sweep, its log and its scores |
| `files/` | The submitted files with their workspace paths |
| `logs/<kernel>/<design>/` | The tool logs of one design |
| `reports/<kernel>/<design>/` | The reports of one design and its settings in `design.yaml` |

The other files of the trial stay as they are, and this includes the complete build in `final/`. RTL and netlists of the submissions go away. If Mason cannot save a file, it deletes no builds. Correct the problem and run the command again.

## Compare agents with `mason analyze`

```sh
mason analyze <run_id>
```

## Inspect trials and submissions

`--trials` shows trials. `--submissions` shows submissions.

## Interpret success rates, interruptions and token counts

TODO

## Export results as CSV

Use `--csv FILE` to export the results.
