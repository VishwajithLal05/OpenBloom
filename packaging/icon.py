"""Redraws packaging/icon.png from the app's SVG icon. Run it after changing the icon."""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
svg = (HERE.parent / "openbloom" / "web" / "icon.svg").read_text()
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get("OPENBLOOM_CHROME"), args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 1024, "height": 1024})
    page.set_content("<style>html,body{margin:0;background:transparent}div{box-sizing:border-box;width:1024px;"
                     "height:1024px;padding:150px;border-radius:230px;background:#14261f}svg{width:100%;height:100%}"
                     f"</style><div>{svg}</div>")
    page.screenshot(path=HERE / "icon.png", omit_background=True)
    browser.close()
