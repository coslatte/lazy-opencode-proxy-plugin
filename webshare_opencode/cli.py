"""Command-line entry point."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .free_pool import DEFAULT_TEST_URL, fetch_proxy_lists, test_pool
from .sync import (
    SyncError,
    default_config_dir,
    fetch_proxies,
    load_config,
    write_config_atomic,
)


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="webshare-opencode", description="Synchronize Webshare with OpenCode Free Proxy Router.",
        epilog=("Examples:\n  export WEBSHARE_API_KEY='…'\n  webshare-opencode sync\n"
                "  webshare-opencode sync --config-dir ~/.config/opencode --dry-run\n"
                "  webshare-opencode sync --check --mode backbone\n"
                "  webshare-opencode sync --show-proxies  # reveals URLs with credentials"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = result.add_subparsers(dest="command", required=True)
    sync = commands.add_parser(
        "sync", help="Fetch Webshare proxies and update free-proxy-router.json",
        epilog=("Examples:\n  webshare-opencode sync\n"
                "  webshare-opencode sync --dry-run\n"
                "  webshare-opencode sync --config-dir /ruta/personalizada --check\n"
                "  webshare-opencode sync --show-proxies  # reveals credentials"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sync.add_argument("--config-dir", type=Path, help="OpenCode configuration directory")
    sync.add_argument("--api-key-env", default="WEBSHARE_API_KEY", metavar="NOMBRE",
                      help="environment variable containing the API key (default: WEBSHARE_API_KEY)")
    sync.add_argument("--mode", choices=("direct", "backbone"), default="direct",
                      help="Webshare list mode (default: direct)")
    action = sync.add_mutually_exclusive_group()
    action.add_argument("--dry-run", action="store_true", help="summarize changes without writing")
    action.add_argument("--check", action="store_true", help="fetch proxies and validate without writing")
    sync.add_argument("--show-proxies", action="store_true", help="reveal full URLs, including credentials")
    free_pool = commands.add_parser(
        "free-pool", help="Collect and test public HTTP proxies (untrusted)",
        description="Find public HTTP proxies and test them against an HTTPS URL.",
        epilog=("Examples:\n  webshare-opencode free-pool\n"
                "  webshare-opencode free-pool --min-working 8 --timeout 6\n"
                "  webshare-opencode free-pool --out ./mi-config.json\n"
                "  webshare-opencode free-pool --list-only"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    free_pool.add_argument("--min-working", type=int, default=6, help="minimum number required (default: 6)")
    free_pool.add_argument("--timeout", type=float, default=5, help="timeout for each probe in seconds")
    free_pool.add_argument("--test-url", default=DEFAULT_TEST_URL, help="public HTTP(S) URL to request through each proxy")
    free_pool.add_argument("--out", type=Path, help="output JSON file (default: plugin config)")
    free_pool.add_argument("--list-only", action="store_true", help="print working proxies without writing config")
    return result


def run(args: argparse.Namespace, environ: dict[str, str] | None = None) -> int:
    if args.command == "free-pool":
        return run_free_pool(args)
    environ = os.environ if environ is None else environ
    key = environ.get(args.api_key_env)
    if not key:
        raise SyncError(f"Environment variable {args.api_key_env} is not set. Export your Webshare API key or select its variable with --api-key-env.")
    directory = (args.config_dir or default_config_dir()).expanduser()
    target = directory / "free-proxy-router.json"
    is_new = not target.exists()
    config = load_config(target)
    proxies = fetch_proxies(key, args.mode)
    if not proxies:
        raise SyncError("Webshare returned zero proxies; the existing configuration is unchanged.")
    config["httpProxies"] = proxies
    if is_new:
        config.update({"alwaysOnProxy": False, "maxRetries": 8, "backoffMs": 1000, "maxBackoffMs": 15000})
    if args.show_proxies:
        print("\n".join(proxies))
    if args.check:
        action = "validated; unchanged"
    elif args.dry_run:
        action = "dry run; not written"
    else:
        write_config_atomic(target, config)
        action = "synchronized"
    print(f"Configuration {action}: {target}")
    print(f"Proxies: {len(proxies)} | Webshare mode: {args.mode}")
    return 0


def run_free_pool(args: argparse.Namespace) -> int:
    from urllib.parse import urlsplit

    parsed_test_url = urlsplit(args.test_url)
    if args.min_working < 1 or args.timeout <= 0 or parsed_test_url.scheme not in {"http", "https"} or not parsed_test_url.netloc:
        raise SyncError("--min-working must be positive, --timeout must be greater than zero, and --test-url must be a valid HTTP(S) URL.")
    candidates = fetch_proxy_lists()
    if not candidates:
        raise SyncError("Could not fetch public proxies from the configured sources.")
    working = test_pool(candidates, args.test_url, args.timeout, args.min_working)
    if len(working) < args.min_working:
        raise SyncError(f"Only {len(working)} proxies worked; {args.min_working} are required. The configuration was not written.")
    proxies = [f"http://{proxy}" for proxy, _latency in working]
    if args.list_only:
        print("\n".join(proxies))
        return 0
    target = args.out.expanduser() if args.out else default_config_dir() / "free-proxy-router.json"
    config = load_config(target)
    config["httpProxies"] = proxies
    if not target.exists():
        config.update({"alwaysOnProxy": False, "maxRetries": 8, "backoffMs": 1000, "maxBackoffMs": 15000})
    write_config_atomic(target, config)
    print(f"Configuration updated: {target}")
    print(f"Public proxies: {len(proxies)} | successful probes: {len(working)}")
    return 0


def main() -> None:
    args = parser().parse_args()
    try:
        run(args)
    except SyncError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
