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
ENV_FILE = ROOT_DIR / ".env"  # auth tokens
TASK_COPY = "task.yaml"  # the task file as the run started, in the run folder and /ro
POLICY_DIR = ROOT_DIR / "policies"
PROMPT_DIR = ROOT_DIR / "prompts"
WORKFLOW_DIR = ROOT_DIR / "workflows"

# Paths inside the sandbox
SANDBOX_WORK = Path("/work")
SANDBOX_RO = Path("/ro")
SANDBOX_HOME = Path("/home/agent")
SANDBOX_BIN = Path("/opt/bin")  # the agent CLI
SANDBOX_RUN = Path("/run/mason")
SUBMIT_SOCKET = SANDBOX_RUN / "submit.sock"
PROXY_SOCKET = SANDBOX_RUN / "proxy.sock"
PROXY_PORT = 3128  # mason forward listens here inside the sandbox

SWEEP_FILE = "sweep.yaml"  # in the workspace of a sweep task
WIDTH_PARAMS = {"base_mul_width", "kar_base_mul_width"}  # Tessera maps these by bitwidth

FINISH = "finish"  # the role choice that ends a trial
NEXT_ROLE_FILE = "next_role.txt"  # in the workspace; the agent writes its role choice here
