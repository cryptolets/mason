# Mason: An Agentic Framework for Cryptographic Hardware Design

Mason runs AI agents on cryptographic hardware design tasks. Agents implement kernels, explore design choices, search design spaces, and optimize for performance, power, and area.

Mason builds on [Tessera](tessera/), which turns each candidate design into measured hardware results. Every agent attempt runs in isolation, so results are reproducible and comparable across agents, tasks, and runs.

## Setup

```bash
git clone --recursive <mason-url>
cd mason
ln -s <path-to>/config.yaml tessera/config.yaml
./setup.sh
```

Tessera is a git submodule in `tessera/`, pinned to one commit. To move the pin, check out a new commit in `tessera/`, then commit the `tessera` path in Mason.
