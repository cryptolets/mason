"""
Paths and fixed values. No logic.
"""
from pathlib import Path

LOG_FORMAT = "%(asctime)s [%(levelname)s] %(message)s"

ROOT_DIR = Path(__file__).resolve().parent.parent
TESSERA_DIR = ROOT_DIR / "tessera"
TRIMMED_DIR = ROOT_DIR / "tessera_trimmed"  # trusted copy that grading uses
ROOTS = {"tessera": TRIMMED_DIR, "kb": ROOT_DIR / "kb"}
AGENTS_FILE = ROOT_DIR / "agents.yaml"
POLICY_DIR = ROOT_DIR / "policies"
DEFAULT_PROMPT = Path("prompts/default.md")  # Mason-relative, for a single session

# Paths inside the sandbox
SANDBOX_WORK = Path("/work")
SANDBOX_RO = Path("/ro")
SANDBOX_HOME = Path("/home/agent")
SUBMIT_SOCKET = Path("/run/mason/submit.sock")

FINISH = "finish"  # the role choice that ends a trial
