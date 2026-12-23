import shutil
from pathlib import Path

from mason.const import INPUTS, RUNS_DIR, TESSERA_DIR, TRIMMED_DIR


def kernel_path(name: str) -> Path:
    level = name.split("_", 1)[0]
    return Path("tessera/kernels") / level / name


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


def clean(run_id: str) -> tuple[int, int]:
    """
    Delete the Tessera build of each submission in a run. Keep the scores, logs and final builds.
    Return the number of builds and their size in bytes.
    """
    run_dir = RUNS_DIR / run_id
    if not run_dir.is_dir():
        raise ValueError(f"unknown run: {run_id}")

    builds = list(run_dir.glob("*/*/*/submissions/*/tessera"))
    size = 0
    for build in builds:
        size += sum(path.lstat().st_size for path in build.rglob("*"))
        shutil.rmtree(build)
    return len(builds), size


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
