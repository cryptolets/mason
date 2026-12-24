"""
Publish Tessera's analysis and selected build files in the trial's read-only folder.
"""
import json
import logging
import re
import shutil
import subprocess
from pathlib import Path

from mason.grading.tessera import analyze

logger = logging.getLogger("mason")

DESIGN_FILES = (
    "design.yaml", "status.yaml", "package/manifest.yaml",
    "logs/catapult.tessera.log", "logs/rtl.tessera.log", "logs/dc.tessera.log",
    "reports/metrics.csv", "reports/ccore.rpt", "reports/dc/timing_summary.json",
)
DC_REPORTS = ("timing_max.rpt", "area_hier.rpt", "resources.rpt", "power.rpt", "qor.rpt")
REDACTED = "[REDACTED]"

# Each pattern matches one group of sensitive entries.
# 1. Test seeds, license messages and server addresses (port@host).
# 2. Passwords, secrets, API keys and authentication tokens.
# 3. Foundry directories and library file extensions.
# 4. Library names and paths.
# 5. Tool settings for libraries and search paths.
PRIVATE = re.compile(
    r"seed\b|license|[0-9]{1,5}@[\w.-]+|"
    r"password|secret|api[_ -]?key|[_-]token\b|token(?:$|['\"]?\s*[:=])|authorization|bearer\s|sk-[\w-]{16,}|"
    r"/(?:ip|pdk|foundry)/|\.(?:db|lib|lef|gds|ndm)\b|"
    r"^lib(?:rary)?$|library\s+['\"]|lib(?:rary)?_(?:name|path|db)|"
    r"target_library|link_library|search_path|catapult_lib|sram_dir",
    re.IGNORECASE,
)
LIBRARY = re.compile(r"\bLibrary\s*[:=]\s*['\"]?([^\s'\"]+)", re.IGNORECASE)


def save_text(path: Path, dest: Path) -> None:
    """
    Keep log and report line numbers intact.
    """
    libraries = set()
    with path.open(errors="replace") as source, dest.open("w") as output:
        for line in source:
            # DC prints the library beside the operating conditions, then repeats it in tables.
            if match := LIBRARY.search(line):
                libraries.add(match[1])
                line = line[:match.start(1)] + REDACTED + line[match.end(1):]
            if PRIVATE.search(line):
                line = REDACTED + "\n"
            elif libraries and not match:
                for name in libraries:
                    line = line.replace(name, REDACTED)
            output.write(line)


def save_files(source: Path, dest: Path) -> None:
    """
    Mirror only the design files and synthesis reports available for this build.
    """
    paths = [source / name for name in DESIGN_FILES]
    for folder in source.glob("reports/dc/pass_*"):
        if folder.name.removeprefix("pass_").isdigit():
            paths.extend(folder / name for name in DC_REPORTS)

    for path in paths:
        if not path.is_file() or path.resolve() != path.absolute():
            continue

        copy = dest / path.relative_to(source)
        copy.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix in (".log", ".rpt"):
            save_text(path, copy)
        else:
            shutil.copyfile(path, copy)


def save_feedback(target: str, submission: Path, output: Path) -> None:
    """
    Grading already saved the target rows. Run analysis once per child kernel.
    """
    tessera = submission / "tessera"
    for kernel in (tessera / "build").iterdir():
        designs = list(kernel.glob("*/design.yaml"))
        if not designs or kernel.is_symlink():
            continue

        dest = output / kernel.name
        dest.mkdir(parents=True)
        if kernel.name == target:
            shutil.copyfile(submission / "designs.json", dest / "designs.json")
        else:
            try:
                rows = analyze(kernel.name, tessera)
                (dest / "designs.json").write_text(json.dumps(rows, indent=2))
            except (subprocess.CalledProcessError, json.JSONDecodeError):
                logger.warning("No analysis for %s in %s", kernel.name, submission)

        for design in designs:
            save_files(design.parent, dest / design.parent.name)
