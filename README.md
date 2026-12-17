# lazy-opencode-proxy-plugin

`lazy-opencode-proxy` is the Textual app for managing proxies used by the [opencode-free-proxy-router](https://github.com/shukoilab/opencode-free-proxy-router) OpenCode plugin. Launch it with `uv run lazy-opencode-proxy`. The `webshare-opencode` CLI provides the same Webshare synchronization and public-pool commands without the TUI.

Requires Python 3.11 or newer. This repository uses [uv](https://docs.astral.sh/uv/) to create the environment and install the project and its dependencies.

## Install

Install `uv` first by following its [official installation instructions](https://docs.astral.sh/uv/getting-started/installation/). Then, from the root of a checkout of this repository, run the script for your operating system. It installs the project, runtime dependencies, and test dependencies into `.venv`.

### Linux

```sh
bash scripts/install.sh
```

### Windows PowerShell

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
```

The scripts run `uv sync --locked --all-extras`. To install manually instead, run that command from the repository root.

## Configure Webshare

1. Create an API key in the [Webshare dashboard](https://proxy.webshare.io/).
2. Set the key in your shell. Do not put it in a command-line argument or commit it to a file.

Linux:

```sh
export WEBSHARE_API_KEY='your-key'
```

Windows PowerShell:

```powershell
$env:WEBSHARE_API_KEY = 'your-key'
```

Start the TUI from the same terminal session where you set the variable:

```console
uv run lazy-opencode-proxy
```

The TUI reads `WEBSHARE_API_KEY` from its process environment. A shell variable that was not exported, a `.env` file, or a key configured in OpenCode is not loaded automatically. If the masked API-key field is empty, the TUI did not inherit the variable; enter the key in that field or close the TUI and relaunch it from a shell where the variable is exported. The key is not saved by the TUI.

## Install and configure the router

Install and enable the [opencode-free-proxy-router](https://github.com/shukoilab/opencode-free-proxy-router) plugin by following its instructions. This repository does not install OpenCode or the plugin; it writes the router's `free-proxy-router.json` configuration file.

On Linux, the default file is `$XDG_CONFIG_HOME/opencode/free-proxy-router.json`, or `~/.config/opencode/free-proxy-router.json` when `XDG_CONFIG_HOME` is unset. On Windows or when using a custom OpenCode config directory, pass that directory with `--config-dir`.

Run a preview first, then synchronize:

Linux:

```sh
uv run webshare-opencode sync --dry-run
uv run webshare-opencode sync
```

Windows PowerShell:

```powershell
uv run webshare-opencode sync --config-dir '<OpenCode config directory>' --dry-run
uv run webshare-opencode sync --config-dir '<OpenCode config directory>'
```

The tool writes the proxy list to `httpProxies` and preserves other settings in the JSON file. If the file does not exist, it creates it with the router's documented defaults. Use `--mode backbone` for a Webshare plan that requires backbone mode. To use a different environment variable for the API key, pass `--api-key-env NAME`.

`--dry-run` shows the proposed update without writing. `--check` fetches the list and validates the current JSON without writing. `--show-proxies` prints full proxy URLs, including credentials; use it only when you intend to reveal those credentials in your terminal output.

## Commands

```sh
uv run lazy-opencode-proxy
uv run webshare-opencode sync --help
uv run webshare-opencode free-pool --help
```

`lazy-opencode-proxy` opens the TUI, with tabs for Webshare synchronization and the public proxy pool. The Webshare key field is masked and is not saved; it is prefilled from `WEBSHARE_API_KEY` when that variable is set. Enter the OpenCode configuration directory on Windows. Use Preview or Validate before Sync now to avoid writing an unintended configuration.

`sync` fetches the authenticated Webshare list and does not test proxy connectivity. It follows the API's pagination links and leaves the existing file unchanged if the list is empty, incomplete, or invalid.

`free-pool` does not use a Webshare API key. It retrieves public proxy lists, tests them against an HTTP(S) URL, and writes the working proxies when it finds the requested minimum (6 by default). If the test URL contains `opencode.ai`, a successful response must include the expected OpenCode models-list markers; other test URLs are checked for HTTP 200 only. `--list-only` prints working proxy URLs without writing the configuration.

Public proxies are run by third parties and are untrusted. The default probe sends a credential-free request to `https://opencode.ai/inference/openai/v1/models`. The proxy operator can see your exit IP and connection destination. Use `--test-url` only with a URL you control or trust, and do not use public proxies for private traffic.

Both commands update only `httpProxies`, preserve other JSON settings, and use an atomic file replacement. New configuration files are created with restrictive permissions where supported. Proxy credentials from Webshare are stored in the router configuration, so restrict access to that file.

## Development

The installer includes test dependencies. Run the test suite with:

```sh
uv run pytest
```
