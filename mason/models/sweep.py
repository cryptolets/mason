"""
The sweep file that the agent writes.
"""
from typing import Any, Union

from pydantic import ValidationInfo, model_validator

from mason.models.base import Strict
from mason.models.task import Choices, Flag, Limit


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
        base = key.split("[")[0]
        if base in limit:
            violations += check_limit(f"{name}.{key}", value, limit[base])
        else:
            violations.append(f"{name}.{key}: not a setting that you can change")
    return violations


class AgentSweep(Strict):
    """
    To validate the sweep, give the task as the context.
    """
    sweep: dict[str, Union[Choices, dict[str, dict[str, Choices]]]]  # deps is the map
    flags: dict[str, Flag] = {}

    @model_validator(mode="after")
    def check(self, info: ValidationInfo):
        task = info.context
        violations = []
        for block, given, limits in (("sweep", self.sweep, task.var_params), ("flags", self.flags, task.var_flags)):
            violations += check_limit(block, given, limits)
            # Tessera has a default for each range and map, but not for each list.
            violations += [f"{block}.{name}: missing" for name, limit in limits.items()
                           if isinstance(limit, list) and name not in given]

        if violations:
            raise ValueError("\n".join(violations))
        return self
