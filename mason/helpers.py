import shutil
from pathlib import Path

from mason.const import INPUTS, RUNS_DIR, TESSERA_DIR, TRIMMED_DIR


def kernel_path(name: str) -> Path:
    level = name.split("_", 1)[0]
    return Path("tessera/kernels") / level / name


def prompt_paths(root: Path) -> dict[str, Path]:
    """
    Find role prompts by filename anywhere under prompts/.
    """
    paths = {}
    for path in (root / "prompts").rglob("*.md"):
        if path.name == "README.md" or not path.is_file():
            continue
        role = path.stem
        if role in paths:
            raise ValueError(f"Duplicate prompt for {role}: {paths[role]} and {path}")
        paths[role] = path
    return paths


def inputs_dir(trial_dir: Path) -> Path:
    """
    Return the inputs that all trials of a run share: runs/<run_id>/inputs/.
    """
    return trial_dir.parents[2] / INPUTS


def set_aside(path: Path) -> None:
    """
    Rename path to <name>.interrupted-<n>, so a new attempt can use its name.
    """
    n = 1
    while (dest := path.with_name(f"{path.name}.interrupted-{n}")).exists():
        n += 1
    path.rename(dest)


def save_design_files(tessera_copy: Path) -> None:
    """
    Save each design's logs, reports and settings in the submission folder.
    """
    submission = tessera_copy.parent
    build = tessera_copy / "build"

    for design in build.glob("*/*"):
        key = design.relative_to(build)

        for name in ("logs", "reports"):
            source = design / name
            if source.is_dir():
                shutil.copytree(source, submission / name / key, dirs_exist_ok=True)

        settings = design / "design.yaml"
        if settings.is_file():
            reports = submission / "reports" / key
            reports.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(settings, reports / settings.name)


def clean(run_id: str) -> int:
    """
    Save the design files and return the number of submission builds removed.
    """
    run_dir = RUNS_DIR / run_id
    if not run_dir.is_dir():
        raise ValueError(f"unknown run: {run_id}")

    builds = list(run_dir.glob("*/*/*/submissions/*/tessera"))

    # Finish all copies first so a failed copy leaves every build intact.
    for build in builds:
        save_design_files(build)

    for build in builds:
        shutil.rmtree(build)

    return len(builds)


def trim(src: Path = TESSERA_DIR, dest: Path = TRIMMED_DIR) -> None:
    """
    Create a trimmed, lightweight copy of Tessera with only the files needed for Mason.
    """
    skip = shutil.ignore_patterns(
        "examples", 
        "__pycache__", 
        "*.pyc", 
        ".*", 
        "build", 
        "config.yaml"
        )

    def ignore(folder, names):
        links = {name for name in names if (Path(folder) / name).is_symlink()}
        return skip(folder, names) | links

    if dest.exists():
        shutil.rmtree(dest)

    dest.mkdir(mode=0o700)
    for name in ("tessera", "kernels", "reference", "docs", "sweeps"):
        shutil.copytree(src / name, dest / name, ignore=ignore)

    shutil.copyfile(src / "config.yaml", dest / "config.yaml")
