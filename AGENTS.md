# Agent instructions

## Project configuration

- The `sync` command integrates Webshare with the `opencode-free-proxy-router` OpenCode plugin. Keep this scope clear in user-facing setup instructions.
- When asked to configure Webshare, guide the user through creating a Webshare API key and setting it locally as `WEBSHARE_API_KEY`. Never ask them to paste the key into chat, print it, or commit it.
- Install and enable the router plugin using its [official instructions](https://github.com/shukoilab/opencode-free-proxy-router). This repository does not install OpenCode or the plugin.
- Run `uv run webshare-opencode sync --dry-run` before writing the configuration. A normal sync updates `httpProxies` in `free-proxy-router.json` and preserves the other settings.
- The CLI's default configuration directory is Linux-specific. On other platforms, identify the user's OpenCode configuration directory and pass it using `--config-dir`.
- The separate `free-pool` command uses unauthenticated public proxies. Explain that they are untrusted and keep this command distinct from authenticated Webshare synchronization.
- The Textual interface is launched with `lazy-opencode-proxy`. Keep its operations delegated to the existing sync and public-pool functions; do not duplicate their HTTP or configuration policy.
- Keep the Webshare API key masked and in memory in the TUI. Never include it in status messages or output.

## Python environment

- Require Python 3.11 or newer and use `uv` as the repository's package and environment manager.
- Keep `uv.lock` in sync with `pyproject.toml`.
- Keep `scripts/install.sh` and `scripts/install.ps1` aligned; both must install the local project and all declared extras with `uv sync --locked --all-extras`.
- Do not add another package manager or duplicate dependency lists in setup scripts.
