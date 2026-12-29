# Builds the ready-to-run download: pyinstaller packaging/openbloom.spec
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT))
from openbloom import __version__

ICON = str(ROOT / "packaging" / "icon.png")
MAC = sys.platform == "darwin"

a = Analysis(
    [str(ROOT / "packaging" / "start.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "openbloom" / "web"), "openbloom/web"), (str(ROOT / "LICENSE"), "."), (str(ROOT / "NOTICE"), "."),
           (str(ROOT / "build" / "THIRD-PARTY-LICENCES.txt"), ".")],
    hiddenimports=["webview"] if sys.platform in ("win32", "darwin") else [],
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "playwright", "PyQt5", "PyQt6", "PySide6", "gi"],
)
pyz = PYZ(a.pure)
if MAC:
    exe = EXE(pyz, a.scripts, exclude_binaries=True, name="OpenBloom", console=False)
    app = BUNDLE(
        COLLECT(exe, a.binaries, a.datas, name="OpenBloom"),
        name="OpenBloom.app", icon=ICON, bundle_identifier="io.github.vishwajithlal05.openbloom", version=__version__,
        info_plist={"NSHighResolutionCapable": True, "LSApplicationCategoryType": "public.app-category.finance",
                    # the window only ever shows the app's own address on this computer
                    "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True}},
    )
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="OpenBloom", icon=ICON, console=sys.platform != "win32")
