"""Command-line entry point."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .sync import SyncError, default_config_dir, fetch_proxies, load_config, write_config_atomic


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="webshare-opencode", description="Sincroniza Webshare con OpenCode Free Proxy Router.",
        epilog=("Ejemplos:\n  export WEBSHARE_API_KEY='…'\n  webshare-opencode sync\n"
                "  webshare-opencode sync --config-dir ~/.config/opencode --dry-run\n"
                "  webshare-opencode sync --check --mode backbone\n"
                "  webshare-opencode sync --show-proxies  # revela URLs con credenciales"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = result.add_subparsers(dest="command", required=True)
    sync = commands.add_parser(
        "sync", help="consulta y sincroniza free-proxy-router.json",
        epilog=("Ejemplos:\n  webshare-opencode sync\n"
                "  webshare-opencode sync --dry-run\n"
                "  webshare-opencode sync --config-dir /ruta/personalizada --check\n"
                "  webshare-opencode sync --show-proxies  # revela credenciales"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sync.add_argument("--config-dir", type=Path, help="directorio de configuración OpenCode")
    sync.add_argument("--api-key-env", default="WEBSHARE_API_KEY", metavar="NOMBRE",
                      help="variable que contiene la API key (por defecto WEBSHARE_API_KEY)")
    sync.add_argument("--mode", choices=("direct", "backbone"), default="direct",
                      help="modo de lista Webshare (por defecto direct)")
    action = sync.add_mutually_exclusive_group()
    action.add_argument("--dry-run", action="store_true", help="resume cambios sin escribir")
    action.add_argument("--check", action="store_true", help="consulta y valida sin escribir")
    sync.add_argument("--show-proxies", action="store_true", help="revela las URLs completas con credenciales")
    return result


def run(args: argparse.Namespace, environ: dict[str, str] | None = None) -> int:
    environ = os.environ if environ is None else environ
    key = environ.get(args.api_key_env)
    if not key:
        raise SyncError(f"No existe la variable {args.api_key_env}. Establece WEBSHARE_API_KEY o indica su nombre con --api-key-env.")
    directory = (args.config_dir or default_config_dir()).expanduser()
    target = directory / "free-proxy-router.json"
    is_new = not target.exists()
    config = load_config(target)
    proxies = fetch_proxies(key, args.mode)
    if not proxies:
        raise SyncError("Webshare devolvió cero proxies; se conserva la configuración existente.")
    config["httpProxies"] = proxies
    config["httpProxy"] = proxies[0]
    if is_new:
        config.update({"alwaysOnProxy": False, "maxRetries": 8, "backoffMs": 1000, "maxBackoffMs": 15000})
    if args.show_proxies:
        print("\n".join(proxies))
    if args.check:
        action = "validada; sin cambios"
    elif args.dry_run:
        action = "simulación; sin escritura"
    else:
        write_config_atomic(target, config)
        action = "sincronizada"
    print(f"Configuración {action}: {target}")
    print(f"Proxies: {len(proxies)} | modo Webshare: {args.mode}")
    return 0


def main() -> None:
    args = parser().parse_args()
    try:
        run(args)
    except SyncError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
