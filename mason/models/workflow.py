"""
Workflows: the roles of a trial and the order in which they run.
"""
from pydantic import Field, TypeAdapter
from typing_extensions import Annotated

from mason.const import FINISH, PROMPT_DIR, WORKFLOW_DIR
from mason.models.base import read_yaml

# Role name -> the roles that can follow it, or finish. The first role starts.
Workflow = dict[str, Annotated[list[str], Field(min_length=1)]]


def load_workflow(name: str) -> Workflow:
    """
    Load workflows/<name>.yaml. Each role needs a prompt file with the same name.
    """
    workflow = TypeAdapter(Workflow).validate_python(read_yaml(WORKFLOW_DIR / f"{name}.yaml"))

    # Find these mistakes now, not hours into a trial.
    missing = set(workflow) - {path.stem for path in PROMPT_DIR.glob("*.md")}
    if missing:
        raise ValueError(f"workflow {name}: no prompt file for {', '.join(sorted(missing))}")

    unknown = {role for choices in workflow.values() for role in choices} - set(workflow) - {FINISH}
    if unknown:
        raise ValueError(f"workflow {name}: unknown roles: {', '.join(sorted(unknown))}")
    return workflow
