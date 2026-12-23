"""
What all models share.
"""
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict


# A misspelled key fails instead of being dropped
class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def read_yaml(path: Path) -> Any:
    with open(path) as f:
        return yaml.safe_load(f)
