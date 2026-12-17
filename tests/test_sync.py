from __future__ import annotations

import json
import stat
from pathlib import Path

import httpx
import pytest

from webshare_opencode.cli import parser, run
from webshare_opencode.sync import SyncError, fetch_proxies, load_config, proxy_url, write_config_atomic
import webshare_opencode.free_pool as free_pool


def row(host: str, username: str = "u@ser", password: str = "p:a ss", port: int = 8080) -> dict[str, object]:
    return {"id": "d-10513", "username": username, "password": password,
            "proxy_address": host, "port": port, "valid": True, "country_code": "US"}


def test_official_response_fields_build_encoded_http_url() -> None:
    assert proxy_url(row("1.2.3.4")) == "http://u%40ser:p%3Aa%20ss@1.2.3.4:8080"


def test_pagination_deduplication_and_stable_order() -> None:
    requests: list[str] = []
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        if "page=1" in str(request.url):
            return httpx.Response(200, json={"count": 3, "next": "?mode=direct&page=2&page_size=25",
                                             "previous": None, "results": [row("2.2.2.2"), row("1.1.1.1")]})
        return httpx.Response(200, json={"count": 3, "next": None,
                                         "results": [row("1.1.1.1")]})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        first = fetch_proxies("fake", client=client)
    assert len(requests) == 2
    assert first == sorted(set(first))
    assert len(first) == 2


@pytest.mark.parametrize("payload", [
    {"count": 2, "next": None, "results": [row("1.1.1.1")]},
    {"count": 1, "next": None, "results": [{"id": "missing fields"}]},
])
def test_incomplete_or_invalid_response_rejected(payload: dict[str, object]) -> None:
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json=payload))) as client:
        with pytest.raises(SyncError):
            fetch_proxies("fake", client=client)


def test_http_error_does_not_echo_api_key() -> None:
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(401))) as client:
        with pytest.raises(SyncError, match="401") as err:
            fetch_proxies("secret-value", client=client)
    assert "secret-value" not in str(err.value)


def test_preserves_options_permissions_and_uses_atomic_replace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import webshare_opencode.sync as sync
    target = tmp_path / "free-proxy-router.json"
    other = {"maxRetries": 10, "backoffMs": 1000, "fallbackUrl": "https://example.test", "future": {"v": 1}}
    target.write_text(json.dumps(other), encoding="utf-8")
    target.chmod(0o640)
    config = load_config(target)
    config.update(httpProxies=["http://u:p@host:80"], httpProxy="http://u:p@host:80")
    replace = sync.os.replace
    replaced_from: list[Path] = []
    def record_replace(source: str | bytes, destination: str | bytes) -> None:
        replaced_from.append(Path(source))
        replace(source, destination)
    monkeypatch.setattr(sync.os, "replace", record_replace)
    write_config_atomic(target, config)
    saved = json.loads(target.read_text())
    assert all(saved[key] == value for key, value in other.items())
    assert stat.S_IMODE(target.stat().st_mode) == 0o640
    assert not list(tmp_path.glob(".*.tmp"))
    assert len(replaced_from) == 1
    assert replaced_from[0].parent == target.parent


def test_malformed_existing_config_is_not_overwritten(tmp_path: Path) -> None:
    target = tmp_path / "free-proxy-router.json"
    original = b'{broken json\n'
    target.write_bytes(original)
    with pytest.raises(SyncError):
        load_config(target)
    assert target.read_bytes() == original


def test_new_file_has_restrictive_permissions(tmp_path: Path) -> None:
    target = tmp_path / "sub" / "free-proxy-router.json"
    write_config_atomic(target, {"httpProxies": ["http://u:p@host:80"]})
    assert json.loads(target.read_text())["httpProxies"]
    assert stat.S_IMODE(target.stat().st_mode) == 0o600


def test_new_file_includes_plugin_documented_defaults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import webshare_opencode.cli as cli
    monkeypatch.setattr(cli, "fetch_proxies", lambda *_: ["http://user:pass@host:80"])
    args = parser().parse_args(["sync", "--config-dir", str(tmp_path)])
    run(args, {"WEBSHARE_API_KEY": "fake"})
    saved = json.loads((tmp_path / "free-proxy-router.json").read_text())
    assert "httpProxy" not in saved
    assert {key: saved[key] for key in ("alwaysOnProxy", "maxRetries", "backoffMs", "maxBackoffMs")} == {
        "alwaysOnProxy": False, "maxRetries": 8, "backoffMs": 1000, "maxBackoffMs": 15000,
    }


def test_dry_run_and_check_do_not_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import webshare_opencode.cli as cli
    target = tmp_path / "free-proxy-router.json"
    target.write_text('{"maxRetries":5}\n', encoding="utf-8")
    before = target.read_bytes()
    monkeypatch.setattr(cli, "fetch_proxies", lambda *_: ["http://user:pass@host:80"])
    for flag in ("--dry-run", "--check"):
        args = parser().parse_args(["sync", "--config-dir", str(tmp_path), flag])
        assert run(args, {"WEBSHARE_API_KEY": "fake"}) == 0
        assert target.read_bytes() == before


def test_sync_does_not_change_existing_primary_proxy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import webshare_opencode.cli as cli
    target = tmp_path / "free-proxy-router.json"
    primary = "http://existing:secret@host:80"
    target.write_text(json.dumps({"httpProxy": primary, "maxRetries": 4}), encoding="utf-8")
    monkeypatch.setattr(cli, "fetch_proxies", lambda *_: ["http://new:secret@host:81"])
    args = parser().parse_args(["sync", "--config-dir", str(tmp_path)])
    run(args, {"WEBSHARE_API_KEY": "fake"})
    saved = json.loads(target.read_text())
    assert saved["httpProxy"] == primary
    assert saved["maxRetries"] == 4
    assert saved["httpProxies"] == ["http://new:secret@host:81"]


def test_empty_response_does_not_destroy_existing_list(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import webshare_opencode.cli as cli
    target = tmp_path / "free-proxy-router.json"
    target.write_text('{"httpProxies":["existing"]}\n', encoding="utf-8")
    monkeypatch.setattr(cli, "fetch_proxies", lambda *_: [])
    args = parser().parse_args(["sync", "--config-dir", str(tmp_path)])
    with pytest.raises(SyncError):
        run(args, {"WEBSHARE_API_KEY": "fake"})
    assert json.loads(target.read_text())["httpProxies"] == ["existing"]


def test_missing_api_key_is_clear(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import webshare_opencode.cli as cli
    monkeypatch.setattr(cli, "fetch_proxies", lambda *_: pytest.fail("must not call API"))
    args = parser().parse_args(["sync", "--config-dir", str(tmp_path)])
    with pytest.raises(SyncError, match="WEBSHARE_API_KEY"):
        run(args, {})


def test_sync_help_contains_examples(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        parser().parse_args(["sync", "--help"])
    assert exc.value.code == 0
    assert "--dry-run" in capsys.readouterr().out


def test_public_proxy_sources_parse_and_deduplicate(monkeypatch: pytest.MonkeyPatch) -> None:
    from io import BytesIO
    monkeypatch.setattr(free_pool, "PROXY_SOURCES", ("https://one.test/list", "https://two.test/list"))
    monkeypatch.setattr(free_pool.urllib.request, "urlopen", lambda *a, **k: BytesIO(
        b"8.8.8.8:8080\n127.0.0.1:80\ninvalid:123\n8.8.8.8:8080\n1.1.1.1:8080\n"))
    assert free_pool.fetch_proxy_lists() == ["1.1.1.1:8080", "8.8.8.8:8080"]


@pytest.mark.parametrize(
    ("test_url", "body", "expected"),
    [
        (free_pool.DEFAULT_TEST_URL, b'{"object":"list","data":[]}', False),
        (free_pool.DEFAULT_TEST_URL, b'{"object":"list","data":[{"id":"opencode/free"}]}', True),
        ("https://example.test/health", b"ok", True),
    ],
)
def test_proxy_validates_genuine_opencode_responses(
    monkeypatch: pytest.MonkeyPatch, test_url: str, body: bytes, expected: bool
) -> None:
    from io import BytesIO

    class Response(BytesIO):
        status = 200

    class Opener:
        addheaders: list[tuple[str, str]] = []

        def open(self, *_args: object, **_kwargs: object) -> Response:
            return Response(body)

    monkeypatch.setattr(free_pool.urllib.request, "build_opener", lambda *_: Opener())
    result = free_pool.test_proxy("1.1.1.1:80", test_url, 1)
    assert (result is not None) is expected


def test_public_pool_stops_after_minimum_and_sorts_by_latency(monkeypatch: pytest.MonkeyPatch) -> None:
    latency = {"1.1.1.1:80": 8, "8.8.8.8:80": 2, "9.9.9.9:80": 5}
    monkeypatch.setattr(free_pool, "test_proxy", lambda proxy, *_: (proxy, latency[proxy]))
    result = free_pool.test_pool(list(latency), "https://example.test", 1, 2, max_workers=3)
    assert result == [("8.8.8.8:80", 2), ("9.9.9.9:80", 5)]


def test_free_pool_updates_only_http_proxies_and_preserves_options(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import webshare_opencode.cli as cli
    target = tmp_path / "free-proxy-router.json"
    target.write_text(json.dumps({"httpProxy": "http://keep:me@host:80", "maxRetries": 3, "fallbackUrl": "https://fallback.test"}))
    monkeypatch.setattr(cli, "fetch_proxy_lists", lambda: ["1.1.1.1:80"])
    monkeypatch.setattr(cli, "test_pool", lambda *args: [("1.1.1.1:80", 12)])
    args = parser().parse_args(["free-pool", "--out", str(target), "--min-working", "1"])
    assert run(args) == 0
    saved = json.loads(target.read_text())
    assert saved == {"httpProxy": "http://keep:me@host:80", "maxRetries": 3,
                     "fallbackUrl": "https://fallback.test", "httpProxies": ["http://1.1.1.1:80"]}


def test_free_pool_requires_minimum_before_writing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import webshare_opencode.cli as cli
    target = tmp_path / "free-proxy-router.json"
    original = b'{"maxRetries":3}\n'
    target.write_bytes(original)
    monkeypatch.setattr(cli, "fetch_proxy_lists", lambda: ["1.1.1.1:80"])
    monkeypatch.setattr(cli, "test_pool", lambda *args: [("1.1.1.1:80", 12)])
    args = parser().parse_args(["free-pool", "--out", str(target), "--min-working", "2"])
    with pytest.raises(SyncError):
        run(args)
    assert target.read_bytes() == original
