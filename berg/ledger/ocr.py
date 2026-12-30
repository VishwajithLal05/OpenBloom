"""Reading words from a picture of a page, on this computer. Uses Tesseract and the English model kept beside this file.

Tesseract is an optional part, because it isn't made for every system. Without it, `available` is False.
"""

from __future__ import annotations

import ctypes
import os
import re
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import cache
from pathlib import Path

DPI = 300
MAX_PAGES = 100
BLOCK, SPARSE = 6, 11  # Tesseract's names for "one even block of text" and "text anywhere on the page"


@dataclass
class Picture:
    """A page in shades of grey, one byte for each dot."""
    data: bytes
    width: int
    height: int
    stride: int


@dataclass
class Seen:
    """A word found in a picture, in dots from the top left corner."""
    text: str
    sure: float  # 0 to 100
    x0: float
    x1: float
    y: float  # its baseline, with the page made level
    height: float


def _folder() -> str:
    path = str(Path(__file__).with_name("ocr-data"))
    if sys.platform == "win32" and not path.isascii():
        # Tesseract can't open a folder such as C:\Users\José, but Windows also has a short plain name for it.
        short = ctypes.create_unicode_buffer(1024)
        if ctypes.windll.kernel32.GetShortPathNameW(path, short, 1024):
            path = short.value
    return path + os.sep


@cache
def available() -> bool:
    try:
        import tesserocr
        with tesserocr.PyTessBaseAPI(path=_folder(), lang="eng"):
            return True
    except (ImportError, OSError, RuntimeError):  # not installed, made for a newer system, or its model is missing
        return False


def _words(picture: Picture, layout: int) -> list[Seen]:
    import tesserocr
    level = tesserocr.RIL.WORD
    found, slopes = [], []
    with tesserocr.PyTessBaseAPI(path=_folder(), lang="eng", psm=layout) as api:
        api.SetImageBytes(picture.data, picture.width, picture.height, 1, picture.stride)
        api.SetSourceResolution(DPI)
        if not api.Recognize():
            return []
        for item in tesserocr.iterate_level(api.GetIterator(), level):
            if item.Empty(level):
                continue
            text, box, base = item.GetUTF8Text(level).strip(), item.BoundingBox(level), item.Baseline(level)
            if not text or not box or not base:
                continue
            (ax, ay), (bx, by) = base
            if bx - ax > 60:
                slopes.append((by - ay) / (bx - ax))
            middle = (ay + by) / 2
            found.append(Seen(text, item.Confidence(level), box[0], box[2], middle, box[3] - box[1]))
    slope = statistics.median(slopes) if slopes else 0
    for w in found:  # a page that was scanned a little askew
        w.y -= slope * (w.x0 + w.x1) / 2
    return found


def _clear(words: list[Seen]) -> int:
    return sum(w.sure > 80 and len(re.findall(r"[A-Za-z0-9]", w.text)) > 2 for w in words)


def _turn(p: Picture) -> Picture:
    """The page turned a quarter to the right."""
    rows = [p.data[i * p.stride:i * p.stride + p.width] for i in range(p.height)][::-1]
    out = bytearray(p.width * p.height)
    for x, row in enumerate(rows):
        out[x::p.height] = row
    return Picture(bytes(out), p.height, p.width, p.height)


def read(pictures: list[Picture]) -> list[tuple[Picture, list[Seen], list[Seen]]]:
    """Two separate readings of each page, and the page itself, which is turned if it lay on its side."""
    def one(picture: Picture) -> tuple[Picture, list[Seen], list[Seen]]:
        best = (picture, _words(picture, BLOCK))
        turned = picture
        for _ in range(3):
            if _clear(best[1]) >= 10:
                break
            turned = _turn(turned)
            words = _words(turned, BLOCK)
            if _clear(words) > _clear(best[1]):
                best = (turned, words)
        return *best, _words(best[0], SPARSE)

    with ThreadPoolExecutor(max(1, min(4, os.cpu_count() or 1))) as pool:
        return list(pool.map(one, pictures))
