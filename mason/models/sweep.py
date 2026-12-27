"""
The sweep file that the agent writes.
"""
from typing import Annotated, Any, Union

from pydantic import Field

from mason.models.base import Strict
from mason.models.task import Choices, Flag, Limit, Task


def check_limit(name: str, given: Any, limit: Limit) -> list[str]:
    """
    Compare a setting with its limit. Return the violations.
    """
    if not isinstance(limit, dict):
        values = given if isinstance(given, list) else [given]
        return [] if all(value in limit for value in values) else [f"{name}: select only from {limit}"]

    if not isinstance(given, dict):
        return [f"{name}: give a map with keys from {list(limit)}"]

    violations = []
    for key, value in given.items():
        # deps can select one use of a child: l0_int_cmul[cmul_output_type=cmul_output_lo]
        base = key.split("[")[0] if name == "sweep.deps" else key
        if base in limit:
            violations += check_limit(f"{name}.{key}", value, limit[base])
        else:
            violations.append(f"{name}.{key}: not a setting that you can change")
    return violations


# Tessera defines the value types for each kernel parameter.
Axis = Annotated[list[Any], Field(min_length=1)]


class AgentSweep(Strict):
    sweep: dict[str, Union[Axis, dict[str, dict[str, Choices]]]]
    flags: dict[str, Flag] = {}

    def check(self, task: Task, additions: set[str]) -> None:
        fixed = (self.sweep.keys() & task.fixed_params.keys()) | (self.flags.keys() & task.fixed_flags.keys())
        if fixed:
            raise ValueError(f"The task fixes {min(fixed)}")

        # Tessera checks Catapult directives against its catalog.
        extra = (additions | {"catapult"}) - task.var_params.keys()
        # Tessera derives bitwidth from the field and removes ii for word-serial designs.
        controlled = task.fixed_params.keys() | task.var_params.keys()
        if "bitwidth" in controlled and extra & {"field", "fields"}:
            raise ValueError("A new field can change the task bitwidth")
        if "ii" in controlled and "word_width" in extra:
            raise ValueError("A new word_width can remove the task ii")

        params = {name: value for name, value in self.sweep.items() if name not in extra}
        violations = []
        for block, given, limits in (("sweep", params, task.var_params), ("flags", self.flags, task.var_flags)):
            violations += check_limit(block, given, limits)
            # Tessera has a default for each range and map, but not for each list.
            violations += [f"{block}.{name}: missing" for name, limit in limits.items()
                           if isinstance(limit, list) and name not in given]

        if violations:
            raise ValueError("\n".join(violations))
