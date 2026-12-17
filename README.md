# webshare-opencode

A local CLI that synchronizes Webshare proxies with the [opencode-free-proxy-router](https://github.com/shukoilab/opencode-free-proxy-router) plugin. Requires Python 3.11 or newer.

## Installation

From a checkout of this project:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
```

To run the tests, install `python -m pip install '.[test]'` and run `pytest`.

## API key

Create an API key in the Webshare dashboard and export it in your shell. Do not pass the key as a command-line argument:

```sh
export WEBSHARE_API_KEY='your-key'
```

Use `--api-key-env NAME` to select a different environment variable. The tool does not print or persist the API key. Proxy credentials are written to the plugin's JSON configuration, which is created with `0600` permissions; restrict access to the configuration directory.

## Usage

```sh
webshare-opencode sync
webshare-opencode sync --config-dir ~/.config/opencode
webshare-opencode sync --dry-run
webshare-opencode sync --check
webshare-opencode sync --mode backbone --check
webshare-opencode sync --show-proxies
webshare-opencode sync --help
webshare-opencode free-pool --help
```

The default Linux destination is `$XDG_CONFIG_HOME/opencode/free-proxy-router.json`, or `~/.config/opencode/free-proxy-router.json` when `XDG_CONFIG_HOME` is unset. `--dry-run` fetches the list and summarizes the proposed update without writing. `--check` queries the API and validates the local JSON without changing it. `--show-proxies` explicitly reveals the full URLs, including credentials.

Example normal output:

```text
Configuration synchronized: /home/user/.config/opencode/free-proxy-router.json
Proxies: 25 | Webshare mode: direct
```

## Webshare data and limitations

The CLI uses the official `GET https://proxy.webshare.io/api/v2/proxy/list/` endpoint, authenticated with `Authorization: Token <API key>`. It follows each `next` link and validates the result count before changing the file. The API paginates using `page` and `page_size`; Webshare documents a limit of 60 proxy-list requests per minute and asks clients to wait 60 seconds after HTTP 429. Manual synchronization sends one request per page.

The default `direct` mode converts the documented `username`, `password`, `proxy_address`, and `port` fields into `http://username:password@host:port`, URL-encoding the username and password components. Select `--mode backbone` for plans that require backbone mode. Both modes produce HTTP proxy URLs for the plugin. The tool does not test proxy connectivity.

An existing configuration must be a valid JSON object. Only `httpProxies` is updated; all other options, including `httpProxy`, are preserved. The plugin documents `httpProxy` as required only when `httpProxies` is absent, so the pool is configured without changing that field. If the file does not exist, it is created with `httpProxies` and the plugin's documented defaults (`alwaysOnProxy: false`, `maxRetries: 8`, `backoffMs: 1000`, `maxBackoffMs: 15000`). An empty list, incomplete response, or error stops the update without replacing the existing file. Writes use a temporary file in the same directory and an atomic replacement; existing file permissions are preserved.

There is no interactive authentication, proxy connectivity testing in `sync`, scheduled task, or automatic refresh. The default config path assumes Linux; use `--config-dir` on other platforms.

## Public proxy pool

The optional `free-pool` subcommand downloads public HTTP proxy lists, tests them concurrently over HTTPS, and writes the proxies that respond:

```sh
webshare-opencode free-pool
webshare-opencode free-pool --min-working 8 --timeout 6
webshare-opencode free-pool --test-url https://api.github.com/zen
webshare-opencode free-pool --out ./my-config.json
webshare-opencode free-pool --list-only
```

This mode is separate from `sync` and does not require an API key. It requires the requested `--min-working` count (6 by default); otherwise it leaves the file unchanged. It updates only `httpProxies`, preserves `httpProxy` and other settings, and uses atomic writes with restrictive permissions for new files. `--list-only` prints the verified public proxy addresses without writing the configuration. When the test URL contains `opencode.ai`, a 200 response must include the expected OpenCode models-list markers; other test URLs are checked for a 200 status only.

Public proxies are operated by third parties and are untrusted. The probe sends a credential-free GET request to the selected test URL through each candidate proxy. TLS is verified for HTTPS URLs, but the proxy operator can see your exit IP and connection destination. Change `--test-url` only to an endpoint you control or trust. Do not use this pool for private traffic. The tool does not schedule automatic runs.
