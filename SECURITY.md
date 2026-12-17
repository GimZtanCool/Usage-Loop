# Security Policy

## Threat Model & Design Principles

`windowshift` was created specifically so developers do **not** have to trust opaque third-party binaries near their AI coding accounts.

- **Zero third-party runtime dependencies:** The entire runtime engine uses Python 3.11+ standard library modules only.
- **No custom credential handling:** `windowshift` never parses, copies, transmits, or intercepts your `~/.codex/auth.json` or `~/.gemini/` credentials. It invokes the official `agy` and `codex` CLIs directly.
- **Isolated execution sandbox:** Every wake-up ping runs inside a freshly created empty temporary directory with read-only / sandboxed CLI flags so the agent has zero access to your source repositories or host files.
- **No telemetry:** Zero analytics, zero external servers, and zero outbound network requests unless you explicitly configure a webhook in `config.toml`.

## Credential Safety Rules

- Never commit `config.toml` (if it contains webhook URLs), `state.json`, `.env`, `auth.json`, or `~/.gemini/` files to Git.
- On cloud VMs (such as Google Cloud Always Free `e2-micro`), restrict permissions on credential and config files (`chmod 600`) and run `windowshift` under a non-root user account.
- If using GitHub Actions, store credentials only in encrypted repository secrets on a **private** repository and review token rotation logs carefully.

## Reporting a Vulnerability

If you discover a security issue in `windowshift`, please open a private security advisory on GitHub (or report it directly to the repository owner) rather than posting exploit details in a public issue.
