# Mason

Mason is an agent harness for [Tessera](tessera/). AI agents edit kernels in a sandbox. Mason grades each attempt in a clean Tessera checkout against hidden oracles.

Mason uses only the public interface of Tessera: the CLI, `analyze --json`, `run_<timestamp>.json`, and the package `manifest.yaml`.

## Setup

```bash
git clone --recursive <mason-url>
cd mason
ln -s <path-to>/config.yaml tessera/config.yaml
./setup.sh
```

Tessera is a git submodule in `tessera/`, pinned to one commit. To move the pin, check out a new commit in `tessera/`, then commit the `tessera` path in Mason.

## Layout

| Path | Contents |
|---|---|
| `tessera/` | Tessera submodule, pinned to one commit |
| `mason/` | Mason package |
| `oracles/` | Hidden test data per task (not in git) |
| `runs/` | Run outputs (not in git) |
