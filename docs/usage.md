# Running an experiment

## Set up Mason and Tessera

Tessera is a git submodule in `tessera/`, pinned to one commit. To move the pin, check out a new commit in `tessera/`, then commit the `tessera` path in Mason.

`setup.sh` installs Mason in editable mode with Click, Pydantic 2 and PyYAML. It also installs the `mason` command.

## Prepare Tessera with `mason trim`

`mason trim` rebuilds `tessera_trimmed/` from the sources, kernels, references, guides and sweeps in `tessera/`. It also copies `config.yaml` for grading. Run it again after you change Tessera.

## Sign in and run a subscription agent

Set up only the CLIs your task uses. Run these commands from the Mason root.

```bash
mkdir -p .secrets
chmod 700 .secrets
```

**Claude Code** — Run `claude setup-token`. Save only the token value in `.secrets/claude.token`. Omit the `CLAUDE_CODE_OAUTH_TOKEN=` prefix. Run `chmod 600 .secrets/claude.token`.

**Codex** — Sign in with ChatGPT. Use a separate login for Mason.

```bash
mkdir -p .secrets/codex
env CODEX_HOME="$PWD/.secrets/codex" codex login --device-auth -c 'cli_auth_credentials_store="file"'
env CODEX_HOME="$PWD/.secrets/codex" codex login status
```

Before each trial, Mason checks that the access token covers the deadline plus five minutes. If needed, Mason asks Codex to renew the login on the host. Only one trial can renew it at a time. Each trial gets a temporary login without the real refresh token. If renewal fails, sign in again and resume the run.

Git ignores `.secrets`. Keep it outside task inputs. Commands inside a trial can read that trial’s credentials. Use trusted tasks and review transcripts before sharing them.

## Set the number of trials and parallel jobs

`trim`, `run`, `analyze` and `clean` run on the host. `new` and `submit` run inside the trial sandbox.

```sh
mason run --task tasks/mod_mul_latency.yaml --trials 2 --jobs 2 -t 8 -p 2
```

## Set thread limits and trial deadlines

| Option | Meaning |
|---|---|
| `--task FILE` | One task YAML file per run |
| `--trials N` | Independent trials for each agent and workflow |
| `-j, --jobs N` | Trials that run at the same time |
| `-t, --threads N` | Threads for the whole run. Each Tessera call gets `N // jobs` threads. |
| `-p, --threads-per-process N` | Threads per tool process, passed to Tessera unchanged |
| `-v, --verbose` | Show debug messages on stderr for `mason run`. |

Use `mason <command> -h` to see all options.

## Resume an interrupted experiment

```sh
mason run --resume <run_id>
```
