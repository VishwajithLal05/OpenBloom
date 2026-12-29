"""Opens the finished download the way a person would and checks that the app works in it.

Takes a picture of the screen on Windows and macOS, where the app has its own window.
--yahoo also asks Yahoo Finance for one price, which needs you to accept its terms.
"""

import io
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


def read_pdfs() -> None:
    """The PDF reader and text recognition are separate libraries inside the download, so make sure they came along."""
    lines = [(700, "13/04/2026 Example shop 10.00 90.00"), (680, "14/04/2026 Example shop 15.00 75.00")]
    text = "BT /F 10 Tf " + " ".join(f"1 0 0 1 40 {y} Tm ({words}) Tj" for y, words in lines) + " ET"
    pdf = ("%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
           "3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F"
           "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>endobj\n"
           f"4 0 obj<</Length {len(text)}>>stream\n{text}\nendstream endobj\ntrailer<</Root 1 0 R>>\n%%EOF")
    assert [r["amount"] for r in preview(pdf.encode())] == ["-10.00", "-15.00"]
    print("Read a PDF statement")
    from PIL import Image, ImageDraw, ImageFont
    page = Image.new("L", (1240, 1754), 255)
    for y, words in lines:
        ImageDraw.Draw(page).text((80, 1754 - y * 2), words, 0, ImageFont.load_default(24))
    out = io.BytesIO()
    page.save(out, "PDF", resolution=150)
    assert [r["amount"] for r in preview(out.getvalue())] == ["-10.00", "-15.00"]
    print("Read a PDF statement that is a picture")


def preview(pdf: bytes) -> list[dict]:
    accounts = json.loads(ask("/api/accounts"))["accounts"]
    account = next(a["id"] for a in accounts if a["type"] == "bank" and not a["placeholder"])
    body = (f'--x\r\nContent-Disposition: form-data; name="account_id"\r\n\r\n{account}\r\n'
            f'--x\r\nContent-Disposition: form-data; name="file"; filename="s.pdf"\r\n\r\n')
    request = urllib.request.Request(URL + "/api/import/preview", body.encode() + pdf + b"\r\n--x--\r\n", {
        "X-OpenBloom": "1", "Content-Type": "multipart/form-data; boundary=x"})
    with urllib.request.urlopen(request, timeout=60) as answer:
        said = json.loads(answer.read())
    assert said["rows"], said
    return said["rows"]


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
        read_pdfs()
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
