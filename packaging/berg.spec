# Builds the ready-to-run download: pyinstaller packaging/berg.spec
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT))
from berg import __version__

ICON = str(ROOT / "packaging" / "icon.png")
MAC = sys.platform == "darwin"
OCR = "berg/ledger/ocr-data"
datas, binaries = [(str(ROOT / OCR), OCR)], []
if sys.platform == "win32":  # its libraries sit in a folder of their own, which PyInstaller doesn't look in
    from PyInstaller.utils.hooks import collect_delvewheel_libs_directory
    datas, binaries = collect_delvewheel_libs_directory("tesserocr", datas=datas, binaries=binaries)

a = Analysis(
    [str(ROOT / "packaging" / "start.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=[*datas, (str(ROOT / "berg" / "web"), "berg/web"), (str(ROOT / "LICENSE"), "."), (str(ROOT / "NOTICE"), "."),
           (str(ROOT / "build" / "THIRD-PARTY-LICENCES.txt"), ".")],
    hiddenimports=["tesserocr", *(["webview"] if sys.platform in ("win32", "darwin") else [])],
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "playwright", "PyQt5", "PyQt6", "PySide6", "gi"],
)
if sys.platform == "linux":
    a.binaries = [(name, str(ROOT / "build" / "no_jbig.so") if "libjbig" in name else path, kind)
                  for name, path, kind in a.binaries]
pyz = PYZ(a.pure)
if MAC:
    exe = EXE(pyz, a.scripts, exclude_binaries=True, name="Berg", console=False)
    app = BUNDLE(
        COLLECT(exe, a.binaries, a.datas, name="Berg"),
        # the identifier keeps the old name, so that macOS sees an update and keeps the window's memory
        name="Berg.app", icon=ICON, bundle_identifier="io.github.vishwajithlal05.openbloom", version=__version__,
        info_plist={"NSHighResolutionCapable": True, "LSApplicationCategoryType": "public.app-category.finance",
                    # the window only ever shows the app's own address on this computer
                    "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True}},
    )
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="Berg", icon=ICON, console=sys.platform != "win32")
