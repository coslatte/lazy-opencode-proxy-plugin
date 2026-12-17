"""Command-line entry point."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .free_pool import DEFAULT_TEST_URL, fetch_proxy_lists, test_pool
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
    free_pool = commands.add_parser(
        "free-pool", help="recopila y prueba proxies HTTP públicos (no confiables)",
        description="Busca proxies HTTP anónimos y los prueba contra una URL HTTPS.",
        epilog=("Ejemplos:\n  webshare-opencode free-pool\n"
                "  webshare-opencode free-pool --min-working 8 --timeout 6\n"
                "  webshare-opencode free-pool --out ./mi-config.json\n"
                "  webshare-opencode free-pool --list-only"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    free_pool.add_argument("--min-working", type=int, default=6, help="cantidad mínima requerida (default: 6)")
    free_pool.add_argument("--timeout", type=float, default=5, help="timeout de cada prueba en segundos")
    free_pool.add_argument("--test-url", default=DEFAULT_TEST_URL, help="URL HTTP(S) pública a consultar mediante cada proxy")
    free_pool.add_argument("--out", type=Path, help="archivo JSON de destino; por defecto el config del plugin")
    free_pool.add_argument("--list-only", action="store_true", help="imprime los proxies válidos sin escribir configuración")
    return result


def run(args: argparse.Namespace, environ: dict[str, str] | None = None) -> int:
    if args.command == "free-pool":
        return run_free_pool(args)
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


def run_free_pool(args: argparse.Namespace) -> int:
    from urllib.parse import urlsplit

    parsed_test_url = urlsplit(args.test_url)
    if args.min_working < 1 or args.timeout <= 0 or parsed_test_url.scheme not in {"http", "https"} or not parsed_test_url.netloc:
        raise SyncError("--min-working debe ser positivo, --timeout mayor que cero y --test-url una URL HTTP(S) válida.")
    candidates = fetch_proxy_lists()
    if not candidates:
        raise SyncError("No se pudieron obtener proxies públicos desde las listas configuradas.")
    working = test_pool(candidates, args.test_url, args.timeout, args.min_working)
    if len(working) < args.min_working:
        raise SyncError(f"Solo funcionaron {len(working)} proxies; se requieren {args.min_working}. No se escribió la configuración.")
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
    print(f"Configuración actualizada: {target}")
    print(f"Proxies públicos: {len(proxies)} | probes correctos: {len(working)}")
    return 0


def main() -> None:
    args = parser().parse_args()
    try:
        run(args)
    except SyncError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
