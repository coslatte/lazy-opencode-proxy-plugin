"""Optional collector and checker for anonymous public HTTP proxies.

Public proxies are untrusted. This command only probes a caller-selected HTTP(S) URL
and never runs as part of the authenticated Webshare synchronization command.
"""

from __future__ import annotations

import concurrent.futures
import ipaddress
import random
import ssl
import time
import urllib.error
import urllib.request

PROXY_SOURCES = (
    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",
    "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/http.txt",
    "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=10000&country=all&ssl=all&anonymity=all",
)
DEFAULT_TEST_URL = "https://opencode.ai/inference/openai/v1/models"
USER_AGENT = "webshare-opencode/0.1.0"
MAX_SOURCE_BYTES = 5_000_000
MAX_WORKERS = 60


def _is_public_proxy(value: str) -> bool:
    """Accept only globally routable IPv4 address and valid TCP port pairs."""
    host, separator, port_text = value.strip().partition(":")
    if not separator or not port_text.isdecimal():
        return False
    try:
        address = ipaddress.ip_address(host)
        port = int(port_text)
    except ValueError:
        return False
    return address.version == 4 and address.is_global and 1 <= port <= 65535


def fetch_proxy_lists(timeout: float = 15.0) -> list[str]:
    """Download configured public lists and return sorted unique public IPv4 proxies."""
    found: set[str] = set()
    context = ssl.create_default_context()
    for source in PROXY_SOURCES:
        request = urllib.request.Request(source, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(
                request, timeout=timeout, context=context
            ) as response:
                content = response.read(MAX_SOURCE_BYTES + 1)
            if len(content) > MAX_SOURCE_BYTES:
                continue
            text = content.decode("utf-8", errors="replace")
        except (OSError, urllib.error.URLError, TimeoutError):
            continue
        for line in text.splitlines():
            candidate = line.strip()
            if _is_public_proxy(candidate):
                found.add(candidate)
    return sorted(found)


def looks_genuine(body: str) -> bool:
    """Check whether a response resembles the OpenCode models endpoint."""
    body = body[:2000]
    return body.lstrip().startswith('{"object":"list"') and "opencode" in body.lower()


def test_proxy(proxy: str, test_url: str, timeout: float) -> tuple[str, int] | None:
    """Return proxy and elapsed milliseconds if the HTTPS probe succeeds."""
    proxy_url = f"http://{proxy}"
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url})
    )
    opener.addheaders = [("User-Agent", USER_AGENT)]
    started = time.monotonic()
    try:
        with opener.open(test_url, timeout=timeout) as response:
            body = response.read(2000).decode("utf-8", errors="ignore")
            if response.status != 200:
                return None
            if "opencode.ai" in test_url and not looks_genuine(body):
                return None
    except (OSError, urllib.error.URLError, TimeoutError, ValueError):
        return None
    return proxy, int((time.monotonic() - started) * 1000)
`

def test_pool(
    proxies: list[str],
    test_url: str,
    timeout: float,
    min_working: int,
    *,
    max_workers: int = MAX_WORKERS,
) -> list[tuple[str, int]]:
    """Probe in bounded batches, stopping once the requested count works."""
    candidates = list(proxies)
    random.SystemRandom().shuffle(candidates)
    working: list[tuple[str, int]] = []
    for start in range(0, len(candidates), max_workers):
        batch = candidates[start : start + max_workers]
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [
                executor.submit(test_proxy, proxy, test_url, timeout) for proxy in batch
            ]
            for future in concurrent.futures.as_completed(futures):
                result = future.result()
                if result is not None:
                    working.append(result)
            working.sort(key=lambda item: item[1])
            if len(working) >= min_working:
                return working[:min_working]
    return sorted(working, key=lambda item: item[1])
