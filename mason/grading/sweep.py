"""
Check the agent's sweep and write the full sweep for Tessera.
"""
from pathlib import Path

import yaml

from mason.models.base import read_yaml
from mason.models.sweep import AgentSweep
from mason.models.task import Task


def prepare_sweep(task: Task, kernel: dict, content: dict, additions: set[str],
                  new_children: set[str], curves: Path) -> dict:
    """
    Check the proposal against the run inputs and expand the choices for Tessera.
    """
    proposed = content.get("flags") if isinstance(content, dict) else None
    if "skip_tests" in task.fixed_flags or (isinstance(proposed, dict) and "skip_tests" in proposed):
        raise ValueError("Only Mason can set flags.skip_tests")

    chosen = AgentSweep.model_validate(content)
    chosen.check(task, additions, new_children)

    sweep = {name: [value] for name, value in task.fixed_params.items()}
    sweep.update(chosen.sweep)
    check_field_width(task, sweep, curves)

    for name, kind in kernel.get("params", {}).items():
        if kind == "width_map" and name in sweep:
            if "bitwidth" not in sweep:
                raise ValueError(f"Set bitwidth for {name}")
            sweep[name] = {width: sweep[name] for width in sweep["bitwidth"]}

    flags = {**task.fixed_flags, **chosen.flags}
    required = task.fixed_flags.get("blackbox", {})
    selected = chosen.flags.get("blackbox", {})
    if not isinstance(required, dict) or not isinstance(selected, dict):
        raise ValueError("Use a map for flags.blackbox")

    blackbox = required.copy()
    for parent, children in selected.items():
        blackbox[parent] = list(dict.fromkeys([*required.get(parent, []), *children]))
    if blackbox:
        flags["blackbox"] = blackbox

    separate = new_children.intersection(child for children in blackbox.values() for child in children)
    if separate:
        flags["skip_tests"] = sorted(separate)

    return {"sweep": sweep, "flags": flags}


def check_field_width(task: Task, sweep: dict, curves: Path) -> None:
    """
    Tessera derives the design bitwidth from the selected field or the widest field in a group.
    Reject a selection if that width falls outside the sweep's allowed bitwidths.
    """
    if "bitwidth" not in sweep or ("fields" not in sweep and "field" not in task.var_params):
        return

    data = read_yaml(curves)
    widths = {f"{name}_{kind}": spec[kind]["bitwidth"] for name, spec in data.items()
              for kind in ("base", "scalar") if kind in spec}
    groups = [[name] for name in sweep.get("field", []) if name != "arb_field"]
    groups.extend(sweep.get("fields", []))
    for group in groups:
        if not group or any(name not in widths for name in group):
            raise ValueError("Use a known field")
        if max(widths[name] for name in group) not in sweep["bitwidth"]:
            raise ValueError("The field changes the task bitwidth")


def check_kernel(original: dict, proposed: dict) -> set[str]:
    """
    Allow edits to parameter declarations and both keys. Return new parameter names.
    """
    editable = {"params", "design_key", "kernel_key"}
    protected = {k: v for k, v in original.items() if k not in editable}
    submitted = {k: v for k, v in proposed.items() if k not in editable}
    if yaml.safe_dump(protected) != yaml.safe_dump(submitted):
        raise ValueError("Only edit params, design_key and kernel_key in kernel.yaml")

    params = proposed.get("params", {})
    if not isinstance(params, dict):
        raise ValueError("Use a map for params")
    return params.keys() - original.get("params", {}).keys()


def write_full_sweep(chosen: dict, seed: int, dest: Path) -> None:
    """
    Add the private grading settings to the submission.
    """
    flags = {**chosen["flags"], "syn_sel": "all", "test_seed": seed}
    dest.write_text(yaml.safe_dump({**chosen, "flags": flags}, sort_keys=False))
