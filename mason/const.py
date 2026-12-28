"""
Paths and fixed values. No logic.
"""
from pathlib import Path

LOG_FORMAT = "%(asctime)s [%(levelname)s] %(message)s"

ROOT_DIR = Path(__file__).resolve().parent.parent
TESSERA_DIR = ROOT_DIR / "tessera"
TRIMMED_DIR = ROOT_DIR / "tessera_trimmed"  # trusted copy that grading uses
VENDOR_DIR = ROOT_DIR / "kb" / "vendor"  # local manuals; runs do not copy them
RUNS_DIR = ROOT_DIR / "runs"
SECRETS_DIR = ROOT_DIR / ".secrets"
TASK_COPY = "task.yaml"  # the task file as the run started, in the run folder and /ro

# Each run copies these to inputs/ in its folder and reads only the copies.
INPUTS = "inputs"
AGENTS_FILE = "agents.yaml"
INPUT_DIRS = ("workflows", "prompts", "policies", "kb", TRIMMED_DIR.name)

# Paths inside the sandbox
SANDBOX_WORK = Path("/work")
SANDBOX_RO = Path("/ro")
SANDBOX_FEEDBACK = Path("/feedback")
SANDBOX_OUTPUT = Path("/output")
SANDBOX_OUTPUTS = Path("/outputs")
SANDBOX_HOME = Path("/home/agent")
SANDBOX_BIN = Path("/opt/bin")  # the agent CLI
SANDBOX_RUN = Path("/run/mason")
SUBMIT_SOCKET = SANDBOX_RUN / "submit.sock"
PROXY_SOCKET = SANDBOX_RUN / "proxy.sock"
PROXY_PORT = 3128  # mason forward listens here inside the sandbox

SWEEP_FILE = "sweep.yaml"  # in the workspace of a sweep task

FINISH = "finish"  # the role choice that ends a trial
NEXT_ROLE_FILE = "next_role.txt"  # in the workspace; the agent writes its role choice here
DISPATCH_FILE = "dispatch.yaml"
