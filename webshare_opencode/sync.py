"""Webshare API access, proxy conversion and safe plugin configuration writes."""

from __future__ import annotations

import json
import os
import stat
import tempfile
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

import httpx

API_URL = "https://proxy.webshare.io/api/v2/proxy/list/"
PAGE_SIZE = 100
TIMEOUT = httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=10.0)


class SyncError(Exception):
    """A safe-to-display error that never includes credentials or proxy URLs."""


def proxy_url(proxy: dict[str, object]) -> str:
    """Build an HTTP URL from Webshare's documented direct proxy fields."""
    try:
        address, port = proxy["proxy_address"], proxy["port"]
        username, password = proxy["username"], proxy["password"]
    except KeyError as exc:
        raise SyncError("Webshare devolvió un proxy sin los campos necesarios.") from exc
    if not isinstance(address, str) or not address or any(ch in address for ch in "/@?#"):
        raise SyncError("Webshare devolvió una dirección de proxy inválida.")
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise SyncError("Webshare devolvió un puerto de proxy inválido.")
    if not isinstance(username, str) or not username or not isinstance(password, str):
        raise SyncError("Webshare devolvió credenciales de proxy inválidas.")
    return f"http://{quote(username, safe='')}:{quote(password, safe='')}@{address}:{port}"


def fetch_proxies(api_key: str, mode: str = "direct", *, client: httpx.Client | None = None) -> list[str]:
    """Fetch every page from Webshare and return sorted, unique HTTP proxy URLs."""
    if not api_key:
        raise SyncError("La clave API está vacía.")
    own_client = client is None
    session = client or httpx.Client(timeout=TIMEOUT, follow_redirects=False)
    url: str | None = API_URL
    params: dict[str, object] | None = {"mode": mode, "page": 1, "page_size": PAGE_SIZE}
    seen_pages: set[str] = set()
    proxies: list[str] = []
    expected_count: int | None = None
    try:
        while url:
            page_url = urljoin(API_URL, url)
            parsed, root = urlsplit(page_url), urlsplit(API_URL)
            if (parsed.scheme, parsed.netloc, parsed.path) != (root.scheme, root.netloc, root.path):
                raise SyncError("Webshare devolvió un enlace de paginación fuera del endpoint oficial.")
            if page_url in seen_pages:
                raise SyncError("Webshare devolvió una paginación repetida o circular.")
            seen_pages.add(page_url)
            try:
                response = session.get(page_url, params=params, headers={
                    "Authorization": f"Token {api_key}", "Accept": "application/json"
                })
            except httpx.TimeoutException as exc:
                raise SyncError("Tiempo de espera agotado al consultar Webshare.") from exc
            except httpx.RequestError as exc:
                raise SyncError("No se pudo conectar con la API de Webshare.") from exc
            if response.status_code in (401, 403):
                raise SyncError("Webshare rechazó la API key o no permite acceder a esta lista (HTTP 401/403).")
            if response.status_code == 429:
                raise SyncError("Webshare aplicó el límite de solicitudes (HTTP 429); espera 60 segundos y vuelve a intentar.")
            if not 200 <= response.status_code < 300:
                raise SyncError(f"La API de Webshare respondió con HTTP {response.status_code}.")
            try:
                payload = response.json()
            except ValueError as exc:
                raise SyncError("Webshare devolvió una respuesta que no es JSON válido.") from exc
            if not isinstance(payload, dict):
                raise SyncError("Webshare devolvió una respuesta JSON con formato inesperado.")
            count, rows, next_url = payload.get("count"), payload.get("results"), payload.get("next")
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise SyncError("Webshare devolvió un recuento de resultados inválido.")
            if expected_count is None:
                expected_count = count
            elif expected_count != count:
                raise SyncError("El total cambió durante la paginación; no se actualizará el archivo.")
            if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                raise SyncError("Webshare devolvió una página incompleta o malformada.")
            proxies.extend(proxy_url(row) for row in rows)
            if next_url is not None and (not isinstance(next_url, str) or not next_url):
                raise SyncError("Webshare devolvió un enlace de paginación inválido.")
            url, params = next_url, None
        assert expected_count is not None
        if len(proxies) != expected_count:
            raise SyncError("La lista llegó incompleta; no se actualizará el archivo.")
        return sorted(set(proxies))
    finally:
        if own_client:
            session.close()


def load_config(path: Path) -> dict[str, object]:
    """Read an existing plugin JSON object or return an empty configuration."""
    if not path.exists():
        return {}
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SyncError(f"No se pudo leer el JSON de configuración en {path}.") from exc
    if not isinstance(config, dict):
        raise SyncError("La configuración del plugin debe ser un objeto JSON.")
    return config


def write_config_atomic(path: Path, config: dict[str, object]) -> None:
    """Atomically replace JSON, preserving mode or using restrictive 0600."""
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o600
    temp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=f".{path.name}.", suffix=".tmp", delete=False) as temp:
            temp_name = temp.name
            os.fchmod(temp.fileno(), mode)
            json.dump(config, temp, indent=2, ensure_ascii=False)
            temp.write("\n")
            temp.flush()
            os.fsync(temp.fileno())
        with open(temp_name, encoding="utf-8") as check:
            json.load(check)
        os.replace(temp_name, path)
    except (OSError, ValueError, TypeError) as exc:
        raise SyncError(f"No se pudo escribir de forma segura la configuración en {path}.") from exc
    finally:
        if temp_name and os.path.exists(temp_name):
            os.unlink(temp_name)


def default_config_dir() -> Path:
    """Return OpenCode's Linux configuration directory."""
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base).expanduser() / "opencode"
