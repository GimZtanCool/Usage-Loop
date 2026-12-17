# Security Design

`windowshift` was designed from day one to be **small enough to audit in 10 minutes**.

## Zero Supply-Chain Surface
- `pyproject.toml` lists **`dependencies = []`**.
- All TOML parsing (`tomllib`), timezone math (`zoneinfo`), file locking (`fcntl`), subprocess execution (`subprocess`), and webhook delivery (`urllib.request`) come directly from the Python standard library.

## Credential Isolation
- `windowshift` **never reads** `~/.codex/auth.json`, `~/.gemini/*`, or OS keyrings.
- It spawns the official `agy` and `codex` binaries as subprocesses with `shell=False` (argument lists, never shell interpolation) so command injection via config values is structurally impossible.
- Every ping runs inside an ephemeral empty temporary directory (`tempfile.TemporaryDirectory`) with read-only / sandboxed CLI flags.

## Webhook & Config Hygiene
- Webhook URLs (which often embed secret tokens) are never echoed in `windowshift status` or `windowshift doctor` output.
- `.gitignore` explicitly blocks `config.toml`, `state.json`, `.env`, `auth.json`, `.codex/`, and `.gemini/` from accidental commits.
