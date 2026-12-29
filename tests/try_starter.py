"""Runs the double-click starter for this system from nothing and waits for the app to answer."""

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent.parent
STARTER = {"win32": ["cmd", "/c", "start.bat"], "darwin": ["./start.command"]}.get(sys.platform, ["./start.sh"])

app = subprocess.Popen([*STARTER, "--no-browser", "--port", "8931"], cwd=ROOT, stdin=subprocess.DEVNULL,
                       env={**os.environ, "OPENBLOOM_HOME": tempfile.mkdtemp()})
try:
    for _ in range(240):
        try:
            with urllib.request.urlopen("http://127.0.0.1:8931/api/status", timeout=5) as answer:
                print("Started:", json.load(answer))
                break
        except OSError:
            if app.poll() is not None:
                sys.exit(f"The starter stopped with code {app.returncode}.")
            time.sleep(1)
    else:
        sys.exit("The app did not answer within four minutes.")
finally:
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(app.pid)], check=False)
    else:
        app.terminate()
