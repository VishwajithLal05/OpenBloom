"""The `openbloom` command."""

from __future__ import annotations

import argparse
import json
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from typing import Any

from . import __version__, config, db

PACKAGED = getattr(sys, "frozen", False)  # the ready-to-run download, which has no terminal of its own


def _free_port(wanted: int) -> int:
    for port in (*range(wanted, wanted + 20), 0):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise SystemExit("No free port was found.")


def _wait(url: str, seconds: float = 20) -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            opener.open(f"{url}/api/status", timeout=1).close()
            return True
        except OSError:
            time.sleep(.1)
    return False


def _already_running(port: int) -> bool:
    """Whether this same book is already open at the usual address."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://127.0.0.1:{port}/api/status", timeout=1) as answer:
            return json.load(answer).get("folder") == str(config.data_dir())
    except (OSError, ValueError, AttributeError):
        return False


def _window() -> Any | None:
    """The library that draws OpenBloom's own window, if this computer can show the app in it."""
    try:
        import webview

        if sys.platform == "win32":
            from webview.platforms import winforms

            if not winforms.is_chromium:  # without Edge WebView2 it would fall back to Internet Explorer
                return None
        return webview
    except Exception as error:  # a missing system part can fail in many ways, and a browser always works
        print(f"No window available: {error}")
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="openbloom", description="Your money and the markets, on your own computer.")
    parser.add_argument("--port", type=int, default=8642, help="first port to try (default 8642)")
    parser.add_argument("--no-browser", action="store_true", help="start without opening the browser")
    parser.add_argument("--window", action="store_true",
                        help="open in its own window (needs: pip install 'openbloom[window]')")
    parser.add_argument("--demo", action="store_true", help="start with the invented demo household")
    parser.add_argument("--version", action="version", version=f"OpenBloom {__version__}")
    if sys.stdout is None or sys.stderr is None:  # a Windows app without a console
        sys.stdout = sys.stderr = open(config.data_dir() / "openbloom.log", "w", encoding="utf-8",  # noqa: SIM115
                                       buffering=1)
    args = parser.parse_args(argv)

    webview = None
    if args.window or (PACKAGED and not args.no_browser and sys.platform in ("win32", "darwin")):
        webview = _window()
        if args.window and not webview:
            raise SystemExit("The window needs one more package: pip install 'openbloom[window]'")
    if not webview and not args.no_browser and not args.demo and _already_running(args.port):
        webbrowser.open(f"http://127.0.0.1:{args.port}")
        return 0

    import uvicorn

    from .server import create_app

    app = create_app()
    if config.book_path().stat().st_size:
        conn = db.connect(config.book_path())
        try:
            if conn.execute("SELECT 1 FROM transactions LIMIT 1").fetchone():
                db.backup(conn, config.backup_dir())
        finally:
            conn.close()
    if args.demo:
        app.state.bloom.set_demo(True)

    port = _free_port(args.port)
    url = f"http://127.0.0.1:{port}"
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    print(f"OpenBloom is running at {url}\nYour book is in {config.data_dir()}\nPress Ctrl+C to stop.")

    if webview:
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        if not _wait(url):
            raise SystemExit("OpenBloom did not start.")
        webview.settings["ALLOW_DOWNLOADS"] = True
        # filling the screen keeps every button in view on small laptops
        webview.create_window("OpenBloom", url, width=1440, height=900, min_size=(800, 560), maximized=True)
        # keeps the panel layout between runs
        webview.start(private_mode=False, storage_path=str(config.data_dir() / "window"))
        server.should_exit = True
        thread.join(5)
        return 0

    app.state.quit = lambda: setattr(server, "should_exit", True)
    if not args.no_browser:
        threading.Thread(target=lambda: _wait(url) and webbrowser.open(url), daemon=True).start()
    server.run()
    return 0
