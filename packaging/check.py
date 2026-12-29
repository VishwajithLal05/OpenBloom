"""Opens the finished download the way a person would and checks that the app works in it.

Takes a picture of the screen on Windows and macOS, where the app has its own window.
--yahoo also asks Yahoo Finance for one price, which needs you to accept its terms.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

DIST = Path(__file__).parent.parent / "dist"
URL = "http://127.0.0.1:8941"


def ask(path: str, body: object = None) -> bytes:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(URL + path, data, {"X-OpenBloom": "1", "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as answer:
        return answer.read()


def unpack(folder: Path) -> Path:
    if sys.platform == "win32":
        return DIST / "OpenBloom-Windows.exe"
    if sys.platform == "darwin":
        subprocess.run(["ditto", "-x", "-k", str(next(DIST.glob("OpenBloom-Mac-*.zip"))), str(folder)], check=True)
        subprocess.run(["codesign", "--verify", "--deep", "--strict", str(folder / "OpenBloom.app")], check=True)
        return folder / "OpenBloom.app" / "Contents" / "MacOS" / "OpenBloom"
    subprocess.run(["tar", "-xzf", str(DIST / "OpenBloom-Linux.tar.gz"), "-C", str(folder)], check=True)
    return folder / "OpenBloom"


def main() -> None:
    folder, home = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
    windowed = sys.platform != "linux"
    command = [str(unpack(folder)), "--port", "8941", "--demo", *([] if windowed else ["--no-browser"])]
    app = subprocess.Popen(command, env={**os.environ, "OPENBLOOM_HOME": str(home)})
    try:
        begun = time.monotonic()
        while True:
            try:
                status = json.loads(ask("/api/status"))
                break
            except OSError:
                if app.poll() is not None or time.monotonic() - begun > 180:
                    log = home / "openbloom.log"
                    said = log.read_text(encoding="utf-8") if log.exists() else ""
                    sys.exit(f"The app did not start (code {app.returncode}).\n{said}")
                time.sleep(.5)
        print(f"Answered after {time.monotonic() - begun:.0f} seconds: {status}")
        assert status["ready"] and status["demo"]
        assert status["can_quit"] is not windowed, "the app is not showing in its own window"
        assert b"OpenBloom" in ask("/") and ask("/js/app.js") and ask("/vendor/lightweight-charts.js")
        if windowed:
            time.sleep(20)
            picture = DIST / f"window-{sys.platform}.png"
            if sys.platform == "darwin":
                subprocess.run(["screencapture", "-x", str(picture)], check=False)
            else:
                from PIL import ImageGrab
                ImageGrab.grab().save(picture)
        if "--yahoo" in sys.argv:
            ask("/api/demo", {"on": False})
            ask("/api/settings", {"market_source": "yahoo"})
            print("Yahoo:", ask("/api/market/quotes?symbols=AAPL")[:300].decode())
        if not windowed:
            ask("/api/quit", {})
            assert app.wait(20) == 0
        else:
            assert app.poll() is None, "the app closed by itself"
    except urllib.error.HTTPError as error:
        sys.exit(f"{error.url} answered {error.code}: {error.read()[:300]!r}")
    finally:
        if app.poll() is None:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(app.pid)], check=False)
            else:
                app.terminate()
    print("The download works.")


if __name__ == "__main__":
    main()
