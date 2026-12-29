"""The `openbloom` command."""

from __future__ import annotations

import argparse
import socket
import threading
import time
import urllib.request
import webbrowser

from . import __version__, config, db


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="openbloom", description="Your money and the markets, on your own computer.")
    parser.add_argument("--port", type=int, default=8642, help="first port to try (default 8642)")
    parser.add_argument("--no-browser", action="store_true", help="start without opening the browser")
    parser.add_argument("--window", action="store_true",
                        help="open in its own window (needs: pip install 'openbloom[window]')")
    parser.add_argument("--demo", action="store_true", help="start with the invented demo household")
    parser.add_argument("--version", action="version", version=f"OpenBloom {__version__}")
    args = parser.parse_args(argv)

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

    if args.window:
        try:
            import webview
        except ImportError:
            raise SystemExit("The window needs one more package: pip install 'openbloom[window]'") from None
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        if not _wait(url):
            raise SystemExit("OpenBloom did not start.")
        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.create_window("OpenBloom", url, width=1440, height=900, min_size=(960, 640))
        webview.start()
        server.should_exit = True
        thread.join(5)
        return 0
    if not args.no_browser:
        threading.Thread(target=lambda: _wait(url) and webbrowser.open(url), daemon=True).start()
    server.run()
    return 0
