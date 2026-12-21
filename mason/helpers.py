import shutil
from pathlib import Path

from mason.const import TESSERA_DIR, TRIMMED_DIR


def kernel_path(name: str) -> Path:
    level = name.split("_", 1)[0]
    return Path("tessera/kernels") / level / name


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
