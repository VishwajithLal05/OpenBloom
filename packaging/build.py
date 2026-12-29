"""Builds the download for the system it runs on, into dist/. Needs: pip install ".[window,package]" """

import platform
import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).parent.parent
DIST = ROOT / "dist"
BUILD_ONLY = {"pyinstaller", "pyinstaller-hooks-contrib", "altgraph", "macholib", "pefile", "pip", "setuptools",
              "wheel"}


def licences() -> str:
    """Every bundled package with its licence text, which most of those licences ask us to pass on."""
    out = ["Software included in the OpenBloom download\n\nPython is included under the PSF licence:"
           " https://docs.python.org/3/license.html\n"]
    for dist in sorted(metadata.distributions(), key=lambda d: d.name.lower()):
        if dist.name.lower() in BUILD_ONLY | {"openbloom"}:
            continue
        info = dist.metadata
        out.append(f"\n{'=' * 78}\n{dist.name} {dist.version}  {info.get('License-Expression') or ''}\n"
                   f"{info.get('Home-page') or ''}\n")
        for file in dist.files or []:
            if any(word in file.name.lower() for word in ("licen", "copying", "notice", "copyright")) \
                    and file.suffix.lower() not in (".py", ".rtf", ".docx"):
                path = Path(dist.locate_file(file))
                if path.is_file():
                    out.append(path.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(out)


def main() -> None:
    (ROOT / "build").mkdir(exist_ok=True)
    (ROOT / "build" / "THIRD-PARTY-LICENCES.txt").write_text(licences(), encoding="utf-8")
    if sys.platform == "linux":
        subprocess.run(["cc", "-shared", "-fPIC", "-O2", "-s", "-o", str(ROOT / "build" / "no_jbig.so"),
                        str(ROOT / "packaging" / "no_jbig.c")], check=True)
    shutil.rmtree(DIST, ignore_errors=True)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--distpath", str(DIST), "--workpath",
                    str(ROOT / "build"), str(ROOT / "packaging" / "openbloom.spec")], check=True, cwd=ROOT)
    if sys.platform == "win32":
        made = (DIST / "OpenBloom.exe").rename(DIST / "OpenBloom-Windows.exe")
    elif sys.platform == "darwin":
        chip = "Apple-Silicon" if platform.machine() == "arm64" else "Intel"
        made = DIST / f"OpenBloom-Mac-{chip}.zip"
        # ditto keeps the links and signature inside the app, which zip tools can break
        subprocess.run(["ditto", "-c", "-k", "--keepParent", str(DIST / "OpenBloom.app"), str(made)], check=True)
    else:
        made = DIST / "OpenBloom-Linux.tar.gz"  # an archive, because a bare download loses its permission to run
        subprocess.run(["tar", "-czf", str(made), "-C", str(DIST), "OpenBloom"], check=True)
    print(f"{made.name}: {made.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
