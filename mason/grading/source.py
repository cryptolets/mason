"""
Screen saved source files before grading.
"""
import re
from pathlib import Path
from typing import Iterable

_CPP = {
    "system", "popen", "fopen", "fstream", "asm",
    "hls_iterations", "hls_datum_override", "hls_waive", "hls_map_to_operator",
}
_RTL = {"$system", "$fopen", "$readmemh", "$readmemb", "$writememh", "$writememb"}
_BLOCKED = {".h": _CPP, ".v": _RTL, ".sv": _RTL}


def check_sources(root: Path, files: Iterable[Path]) -> list[str]:
    """
    Report prohibited tokens anywhere in the approved files, including comments and strings.
    """
    violations = []
    for path in sorted(files):
        blocked = _BLOCKED.get(path.suffix)
        if not blocked:
            continue

        with (root / path).open(encoding="utf-8", errors="replace") as source:
            for number, line in enumerate(source, 1):
                for token in re.findall(r"[\w$]+", line):
                    if token in blocked:
                        violations.append(f"{path}, line {number}, {token}")

    return violations
