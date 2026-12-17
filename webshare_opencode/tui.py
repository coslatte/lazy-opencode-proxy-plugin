"""Interactive terminal interface for Webshare proxy configuration."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from textual import work
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.theme import Theme
from textual.widgets import (
    Button,
    Footer,
    Input,
    Label,
    Select,
    Static,
    TabbedContent,
    TabPane,
)

from .free_pool import DEFAULT_TEST_URL, fetch_proxy_lists, test_pool
from .sync import (
    SyncError,
    default_config_dir,
    fetch_proxies,
    load_config,
    write_config_atomic,
)

EVERGREEN_THEME = Theme(
    name="evergreen",
    primary="#2e8b57",
    secondary="#397354",
    accent="#9be6b6",
    foreground="#e4f1e8",
    background="#071b14",
    surface="#0a241a",
    panel="#103a29",
    success="#8fdbab",
    warning="#e7cf86",
    error="#ffb8a8",
    dark=True,
)


class ProxyApp(App[None]):
    """Textual interface for the existing sync and free-pool operations."""

    TITLE = "lazy opencode proxy"
    SUB_TITLE = "Configure opencode-free-proxy-router"
    BINDINGS = [("q", "quit", "Quit")]

    CSS = """
    Screen {
        background: $background;
        color: $foreground;
    }

    #layout {
        width: 100%;
        max-width: 110;
        height: 1fr;
        padding: 1 2;
    }

    #heading {
        color: #8fdbab;
        text-style: bold;
    }

    #intro {
        color: #a5bdad;
        margin-bottom: 1;
    }

    TabbedContent {
        height: 1fr;
        border: round #285c42;
    }

    TabbedContent > ContentTabs {
        background: #0d2b20;
    }

    TabbedContent > ContentTabs > ContentTab {
        color: #b8cdbd;
        background: #0d2b20;
    }

    TabbedContent > ContentTabs > ContentTab.-active {
        color: #e9fff0;
        background: #1e6845;
        text-style: bold;
    }

    TabPane {
        padding: 1 2;
        background: #0a241a;
    }

    .field-label {
        margin-top: 1;
        color: #d4e7da;
    }

    Input, Select {
        margin-top: 0;
        color: #e7f4eb;
        background: #0e3022;
        border: tall #286343;
    }

    Input:focus, Select:focus {
        border: tall #74d99a;
    }

    .help {
        color: #b1c9b8;
        margin: 0 0 1 0;
    }

    .actions {
        height: auto;
        margin-top: 1;
    }

    Button {
        margin-right: 1;
        color: #e8f5ec;
        background: #185137;
    }

    Button:hover {
        background: #246c49;
    }

    Button:focus {
        border: tall #9be6b6;
    }

    Button.-primary {
        color: #071b14;
        background: #65cb89;
        text-style: bold;
    }

    Button.-primary:hover {
        background: #8be0a8;
    }

    .status {
        height: auto;
        min-height: 2;
        margin-top: 1;
        padding: 1;
        color: #8fdbab;
        background: #103a29;
        border-left: tall #43a96c;
    }

    .result {
        height: auto;
        max-height: 10;
        overflow-y: auto;
        padding: 0 1;
        color: #d5e9dc;
    }

    Footer {
        color: #c0d7c8;
        background: #0d2b20;
    }

    Footer > .footer--key {
        color: #f0fff4;
        background: #205d3e;
    }
    """

    def on_mount(self) -> None:
        self.register_theme(EVERGREEN_THEME)
        self.theme = "evergreen"

    def compose(self) -> ComposeResult:
        with Vertical(id="layout"):
            yield Label("Webshare → OpenCode Free Proxy Router", id="heading")
            yield Static(
                "Choose a task. Network requests run in the background; the API key is not saved.",
                id="intro",
            )
            with TabbedContent(initial="sync-tab"):
                with TabPane("Webshare", id="sync-tab"):
                    with VerticalScroll():
                        yield Label("Webshare API key", classes="field-label")
                        yield Input(
                            value=os.environ.get("WEBSHARE_API_KEY", ""),
                            placeholder="Read from WEBSHARE_API_KEY or enter a key",
                            password=True,
                            id="api-key",
                        )
                        yield Label("OpenCode configuration directory", classes="field-label")
                        yield Input(
                            placeholder="Linux default is ~/.config/opencode; enter the Windows OpenCode config path",
                            id="sync-config-dir",
                        )
                        yield Label("Webshare mode", classes="field-label")
                        yield Select(
                            (("Direct", "direct"), ("Backbone", "backbone")),
                            value="direct",
                            allow_blank=False,
                            id="sync-mode",
                        )
                        yield Static(
                            "Preview and validate do not write the configuration. Sync updates httpProxies.",
                            classes="help",
                        )
                        with Horizontal(classes="actions"):
                            yield Button("Preview", id="sync-preview")
                            yield Button("Validate", id="sync-check")
                            yield Button("Sync now", id="sync-write", variant="primary")
                        yield Static("Ready", id="sync-status", classes="status", markup=False)
                        yield Static("", id="sync-result", classes="result", markup=False)
                with TabPane("Public pool", id="pool-tab"):
                    with VerticalScroll():
                        yield Static(
                            "This mode uses unauthenticated public proxies. They are untrusted; do not use them for private traffic.",
                            classes="help",
                        )
                        yield Label("Minimum working proxies", classes="field-label")
                        yield Input(value="6", type="integer", id="pool-minimum")
                        yield Label("Timeout per proxy (seconds)", classes="field-label")
                        yield Input(value="5", type="number", id="pool-timeout")
                        yield Label("Test URL (HTTP or HTTPS)", classes="field-label")
                        yield Input(value=DEFAULT_TEST_URL, id="pool-test-url")
                        yield Label("Output JSON file (optional)", classes="field-label")
                        yield Input(placeholder="Blank uses the default router config", id="pool-output")
                        with Horizontal(classes="actions"):
                            yield Button("Find and update config", id="pool-write", variant="primary")
                            yield Button("List working proxies", id="pool-list")
                        yield Static("Ready", id="pool-status", classes="status", markup=False)
                        yield Static("", id="pool-result", classes="result", markup=False)
            yield Footer()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        button_id = event.button.id
        if button_id in {"sync-preview", "sync-check", "sync-write"}:
            action = {
                "sync-preview": "preview",
                "sync-check": "check",
                "sync-write": "write",
            }[button_id]
            api_key = self.query_one("#api-key", Input).value.strip() or os.environ.get("WEBSHARE_API_KEY", "").strip()
            if not api_key:
                self._show_result(
                    "sync",
                    "This TUI process cannot see WEBSHARE_API_KEY. Enter it above or launch from a shell where it is exported.",
                    error=True,
                )
                return
            mode_value = self.query_one("#sync-mode", Select).value
            values = {
                "api_key": api_key,
                "config_dir": self.query_one("#sync-config-dir", Input).value.strip(),
                "mode": str(mode_value),
                "action": action,
            }
            self._start_task("sync", "Working with the Webshare API…", values)
        elif button_id in {"pool-write", "pool-list"}:
            values = {
                "minimum": self.query_one("#pool-minimum", Input).value,
                "timeout": self.query_one("#pool-timeout", Input).value,
                "test_url": self.query_one("#pool-test-url", Input).value.strip(),
                "output": self.query_one("#pool-output", Input).value.strip(),
                "list_only": button_id == "pool-list",
            }
            self._start_task("pool", "Finding and checking public proxies…", values)

    def _start_task(self, task: str, status: str, values: dict[str, Any]) -> None:
        self._show_result(task, status)
        for button in self.query(Button):
            button.disabled = True
        self.run_task(task, values)

    @work(thread=True, exclusive=True)
    def run_task(self, task: str, values: dict[str, Any]) -> None:
        try:
            result = self._run_sync(values) if task == "sync" else self._run_pool(values)
        except Exception as exc:
            self.call_from_thread(self._finish_task, task, f"Error: {exc}", True)
        else:
            self.call_from_thread(self._finish_task, task, result, False)

    @staticmethod
    def _run_sync(values: dict[str, Any]) -> str:
        key = values["api_key"]
        mode = values["mode"]
        directory = Path(values["config_dir"]).expanduser() if values["config_dir"] else default_config_dir()
        target = directory / "free-proxy-router.json"
        is_new = not target.exists()
        config = load_config(target)
        proxies = fetch_proxies(key, mode)
        if not proxies:
            raise SyncError("Webshare returned zero proxies; the existing configuration is unchanged.")

        config["httpProxies"] = proxies
        if is_new:
            config.update({"alwaysOnProxy": False, "maxRetries": 8, "backoffMs": 1000, "maxBackoffMs": 15000})

        action = values["action"]
        if action == "write":
            write_config_atomic(target, config)
            status = "synchronized"
        elif action == "check":
            status = "validated; unchanged"
        else:
            status = "preview; not written"
        return f"Configuration {status}: {target}\nProxies: {len(proxies)} | Webshare mode: {mode}"

    @staticmethod
    def _run_pool(values: dict[str, Any]) -> str:
        try:
            minimum = int(values["minimum"])
            timeout = float(values["timeout"])
        except ValueError as exc:
            raise SyncError("Minimum and timeout must be numbers.") from exc

        test_url = values["test_url"]
        parsed_url = urlsplit(test_url)
        if minimum < 1 or timeout <= 0 or parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
            raise SyncError("Minimum must be positive, timeout must be greater than zero, and test URL must be HTTP(S).")

        candidates = fetch_proxy_lists()
        if not candidates:
            raise SyncError("Could not fetch public proxies from the configured sources.")
        working = test_pool(candidates, test_url, timeout, minimum)
        if len(working) < minimum:
            raise SyncError(f"Only {len(working)} proxies worked; {minimum} are required. The configuration was not written.")

        if values["list_only"]:
            proxy_lines = "\n".join(f"http://{proxy}" for proxy, _latency in working)
            return f"Working public proxies: {len(working)}\n{proxy_lines}"

        target = Path(values["output"]).expanduser() if values["output"] else default_config_dir() / "free-proxy-router.json"
        config = load_config(target)
        config["httpProxies"] = [f"http://{proxy}" for proxy, _latency in working]
        if not target.exists():
            config.update({"alwaysOnProxy": False, "maxRetries": 8, "backoffMs": 1000, "maxBackoffMs": 15000})
        write_config_atomic(target, config)
        return f"Configuration updated: {target}\nPublic proxies: {len(working)} | successful probes: {len(working)}"

    def _finish_task(self, task: str, result: str, error: bool) -> None:
        for button in self.query(Button):
            button.disabled = False
        self._show_result(task, result, error=error)

    def _show_result(self, task: str, message: str, *, error: bool = False) -> None:
        self.query_one(f"#{task}-status", Static).update(message.splitlines()[0])
        self.query_one(f"#{task}-result", Static).update("\n".join(message.splitlines()[1:]))
        status = self.query_one(f"#{task}-status", Static)
        status.styles.color = "#ffb8a8" if error else "#8fdbab"


def main() -> None:
    """Launch the terminal interface."""
    ProxyApp().run()
