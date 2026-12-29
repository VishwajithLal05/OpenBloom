"""Reading PDF bank and card statements on this computer.

A PDF has no table, only letters at positions. So the letters are put back into lines, the table's
heading tells which column is which, and the printed balance is used to check every amount. Anything
that can't be settled that way is marked for the person to look at. It is never guessed silently.

Pages that hold a picture of the text go through text recognition first (ocr.py). Each is read twice in different
ways, and what the two readings disagree on is tried against the balance or marked.
"""

from __future__ import annotations

import ctypes
import hashlib
import math
import re
import threading
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from itertools import pairwise
from typing import Any

import pypdfium2 as pdfium
import pypdfium2.raw as c

from .. import __version__
from . import ocr
from .money import LedgerError

MAX_PAGES = 400
_pdfium = threading.Lock()  # PDFium can only be used by one thread at a time

DIRECTION = "Money in or out? The statement doesn’t say."
BROKEN = "The printed balance doesn’t follow. This amount may be wrong, or a line before it may be missing."
UNDATED = "No date is printed on this line, so the one above it was used."
WORDLESS = "No description was found for this amount."
BOTH = "This line has both money in and money out."
UNPROVEN = "This was read from a picture, and no balance confirms the amount."
UNSURE_DAY = "The date was hard to read in the picture."
UNORDERED = "This date doesn’t follow the ones around it, so it may have been misread."


class Locked(Exception):
    """The PDF needs a password."""


# Letters to lines -----------------------------------------------------------------


@dataclass
class Word:
    text: str
    x0: float
    x1: float


@dataclass
class Line:
    page: int
    y: float
    size: float
    words: list[Word]

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)


Box = tuple[float, float, float, float]  # left, bottom, right, top


@dataclass
class Letter:
    text: str
    x0: float
    x1: float
    y: float  # the baseline
    size: float
    ink: float  # where the drawn shape ends, which can differ from x1 if the font states wrong widths


@dataclass
class Page:
    """What a page holds, for the report about a PDF that can't be read."""
    width: float
    height: float
    turned: int
    letters: int = 0
    unknown: int = 0  # letters whose font doesn't say which letter they are
    pictures: int = 0
    covered: float = 0  # the share of the page under its largest picture
    shapes: int = 0
    fields: int = 0


# Different characters for the same thing, as fonts and Arabic text settings print them.
_SAME = str.maketrans({"‐": "-", "‑": "-", "‒": "-", "–": "-", "−": "-", "⁄": "/", "∕": "/", "٫": ".",
                       "٬": ",", "٪": "%"})


def _turned(box: Box, turn: float) -> Box:
    left, bottom, right, top = box
    if turn == 1:
        return -top, left, -bottom, right
    if turn == 2:
        return -right, -top, -left, -bottom
    if turn == 3:
        return bottom, -right, top, -left
    return box


def _letters(page: pdfium.PdfPage, about: Page) -> list[Letter]:
    """Each visible letter with its place, turned upright."""
    text = page.get_textpage()
    found: list[tuple[float, str, Box, Box, tuple[float, float]]] = []
    box, x, y = c.FS_RECTF(), ctypes.c_double(), ctypes.c_double()
    left, right, bottom, top = (ctypes.c_double() for _ in range(4))
    for i in range(text.count_chars()):
        code = c.FPDFText_GetUnicode(text, i)
        if c.FPDFText_IsGenerated(text, i) == 1 or chr(code).isspace():
            continue
        about.letters += 1
        if code in (0, 0xFFFD) or 0xE000 <= code <= 0xF8FF or c.FPDFText_HasUnicodeMapError(text, i) == 1:
            about.unknown += 1
        letter = unicodedata.normalize("NFKC", chr(code)).translate(_SAME).strip()
        if not letter or not letter.isprintable():
            continue
        if not (c.FPDFText_GetLooseCharBox(text, i, box) and c.FPDFText_GetCharOrigin(text, i, x, y)):
            continue
        loose = (box.left, box.bottom, box.right, box.top)
        ink = (left.value, bottom.value, right.value, top.value) \
            if c.FPDFText_GetCharBox(text, i, left, right, bottom, top) else loose
        turn = round(c.FPDFText_GetCharAngle(text, i) / (math.pi / 2), 2) % 4
        found.append((turn, letter, loose, ink, (x.value, y.value)))
    text.close()
    if not found:
        return []
    # Watermarks and margin notes run in another direction from the statement itself.
    main = Counter(f[0] for f in found).most_common(1)[0][0]
    out, heights = [], defaultdict(list)
    for turn, letter, loose, ink, at in found:
        if turn != main:
            continue
        x0, low, x1, high = _turned(loose, main)
        _, ink_low, ink_end, ink_high = _turned(ink, main)
        out.append(Letter(letter, x0, max(x1, ink_end), _turned((*at, *at), main)[1], high - low, ink_end))
        if re.fullmatch(r"[A-Z0-9]", letter):
            heights[round(high - low, 1)].append(ink_high - ink_low)
    # Some fonts, often those with Arabic letters, state a height far from what they draw. Trust the drawing.
    real = {stated: sorted(h)[len(h) // 2] / 0.72 for stated, h in heights.items()}
    usual = sorted(real.values())[len(real) // 2] if real else 0
    for item in out:
        size = real.get(round(item.size, 1), item.size if item.size > 0.5 else usual)
        if size > 0 and not 0.7 < item.size / size < 1.45:
            item.size = size
    return out


def _lines(letters: list[Letter], page: int) -> list[Line]:
    rows: list[list[Letter]] = []
    for item in sorted(letters, key=lambda i: -i.y):
        if rows and rows[-1][0].y - item.y <= 0.3 * min(item.size, rows[-1][0].size):
            rows[-1].append(item)
        else:
            rows.append([item])
    lines = []
    for row in rows:
        row.sort(key=lambda i: i.x0)
        words: list[Word] = []
        previous: Letter | None = None
        for item in row:
            if previous and item.text == previous.text and abs(item.x0 - previous.x0) < 0.12 * item.size:
                continue  # some banks print a letter twice to make it bold
            if previous and previous.x1 - item.x0 > 0.3 * item.size:
                words[-1].x1 = max(words[-1].x0, previous.ink)  # the stated width runs over the next letter
            if previous and item.x0 - words[-1].x1 < 0.14 * item.size:
                words[-1].text += item.text
                words[-1].x1 = max(words[-1].x1, item.x1)
            else:
                words.append(Word(item.text, item.x0, item.x1))
            previous = item
        lines.append(Line(page, row[0].y, sorted(i.size for i in row)[len(row) // 2], words))
    return lines


def _look(page: pdfium.PdfPage) -> Page:
    width, height = page.get_size()
    about = Page(width, height, page.get_rotation())
    for item in page.get_objects(max_depth=4):
        if item.type == c.FPDF_PAGEOBJ_IMAGE:
            about.pictures += 1
            left, bottom, right, top = item.get_bounds()
            about.covered = max(about.covered, (right - left) * (top - bottom) / (width * height or 1))
        elif item.type == c.FPDF_PAGEOBJ_PATH:
            about.shapes += 1
    about.fields = c.FPDFPage_GetAnnotCount(page)
    return about


def read_pages(raw: bytes, password: str = "") -> tuple[list[Line], list[Page]]:
    with _pdfium:
        try:
            document = pdfium.PdfDocument(raw, password=password or None)
        except pdfium.PdfiumError as error:
            if getattr(error, "err_code", None) == c.FPDF_ERR_PASSWORD or "password" in str(error).lower():
                raise Locked from None
            raise LedgerError("This PDF is damaged and can’t be read. Download it from your bank again.") from None
        try:
            if len(document) > MAX_PAGES:
                raise LedgerError(f"This PDF has more than {MAX_PAGES} pages. Import a shorter period.")
            lines, pages = [], []
            for number in range(len(document)):
                page = document[number]
                about = _look(page)
                # Some banks fill a form with the entries. This turns its fields into ordinary text, in memory only.
                if about.fields and c.FPDFPage_Flatten(page, c.FLAT_NORMALDISPLAY) == c.FLATTEN_SUCCESS:
                    page.close()
                    page = document[number]
                lines += _lines(_letters(page, about), number + 1)
                pages.append(about)
                page.close()
            return lines, pages
        except pdfium.PdfiumError:
            raise LedgerError("A page of this PDF is damaged and can’t be read.") from None
        finally:
            document.close()


# Pictures to lines ----------------------------------------------------------------

_NUMBERLIKE = re.compile(r"\D{0,4}\d[\d.,/\-]*\d(\D{0,3})")
_ALIKE = str.maketrans("OoIl", "0011")  # letters that recognition gives for digits
_DATELIKE = re.compile(r"\w{1,3}([/.\-])\w{1,4}\1\w{2,6}")
_recognised: tuple[bytes, dict[int, Any]] = (b"", {})  # the last PDF, so that a changed option doesn't read it again


@dataclass
class Doubt:
    """A word that the two readings of a picture see differently."""
    word: Word
    other: str
    page: int
    y: float


def _recognise(raw: bytes, password: str, numbers: list[int]) -> dict[int, Any]:
    """Page number to (scale, height in dots, first reading, second reading)."""
    global _recognised
    key = hashlib.sha256(raw + repr(numbers).encode()).digest()
    if _recognised[0] == key:
        return _recognised[1]
    out: dict[int, Any] = {}
    for start in range(0, len(numbers), 4):  # a few at a time, because pictures of pages are large
        pictures = []
        with _pdfium:
            document = pdfium.PdfDocument(raw, password=password or None)
            document.init_forms()
            for number in numbers[start:start + 4]:
                page = document[number - 1]
                scale = min(ocr.DPI / 72, 4200 / max(page.get_size()))
                image = page.render(scale=scale, grayscale=True)
                pictures.append((scale, ocr.Picture(bytes(image.buffer), image.width, image.height, image.stride)))
                image.close()
                page.close()
            document.close()
        for number, (scale, _), (turned, first, second) in zip(
                numbers[start:], pictures, ocr.read([p for _, p in pictures])):
            out[number] = scale, turned.height, first, second
    _recognised = key, out
    return out


def _is_number(text: str) -> bool:
    return bool(_read_day(text) or re.fullmatch(rf"{_STRICT[2]}|{_STRICT[3]}", text))


def _seen_lines(number: int, scale: float, height: int, first: list[ocr.Seen], second: list[ocr.Seen]
                ) -> tuple[list[Line], list[Doubt]]:
    """The lines of a page that was recognised, and the numbers and dates in it that were read in two ways."""
    def tidy(words: list[ocr.Seen]) -> list[ocr.Seen]:
        out = []
        for w in words:
            text = unicodedata.normalize("NFKC", w.text).translate(_SAME).strip("|[]{}_~=—‘’“”'\"")
            digits = text.translate(_ALIKE)
            if digits != text and re.search(r"\d", text) and _is_number(digits):
                text = digits
            if re.search(r"\w", text) or text in ("-", "+", "("):
                out.append(ocr.Seen(text, w.sure, w.x0, w.x1, w.y, w.height))
        return out

    first, second = tidy(first), tidy(second)
    tall = sorted(w.height for w in first if re.fullmatch(r"[A-Z0-9]{2,}", w.text) and w.sure > 60)
    size = tall[len(tall) // 2] / 0.72 if tall else 10 * scale
    others: dict[int, str] = {}
    for b in second:
        same = [a for a in first if abs(a.y - b.y) < 0.4 * size
                and min(a.x1, b.x1) - max(a.x0, b.x0) > 0.5 * min(a.x1 - a.x0, b.x1 - b.x0)]
        if not same:
            if b.sure > 60:
                first.append(b)
                others[id(b)] = ""
        elif len(same) == 1 and same[0].text == b.text:
            others[id(same[0])] = b.text
        elif _is_number(b.text) and not any(_is_number(a.text) for a in same):
            first = [a for a in first if all(a is not s for s in same)] + [b]
            others[id(b)] = " ".join(a.text for a in same)
        elif len(same) == 1:
            others[id(same[0])] = b.text
    rows: list[list[ocr.Seen]] = []
    for w in sorted(first, key=lambda w: w.y):
        if rows and w.y - sum(o.y for o in rows[-1]) / len(rows[-1]) <= 0.4 * size:
            rows[-1].append(w)
        else:
            rows.append([w])
    lines, doubts = [], []
    for row in rows:
        y = (height - sum(w.y for w in row) / len(row)) / scale
        words = []
        for w in sorted(row, key=lambda w: w.x0):
            # A number that fell apart at its comma or point, such as "72.321 ,63"
            joined = words[-1].text + w.text if words and w.x0 / scale - words[-1].x1 < 0.5 * size / scale else ""
            if joined and (words[-1].text[-1] in ".," or w.text[0] in ".,") and _is_number(joined.lstrip("+-(")):
                words[-1].text = joined
                words[-1].x1 = w.x1 / scale
                continue
            words.append(Word(w.text, w.x0 / scale, w.x1 / scale))
            if others.get(id(w), "") != w.text and _NUMBERLIKE.search(w.text + " " + others.get(id(w), "")):
                doubts.append(Doubt(words[-1], others.get(id(w), ""), number, y))
        lines.append(Line(number, y, size / scale, words))
    return lines, doubts


def _orders(entries: list[Entry]) -> dict[int, bool]:
    """For each entry, whether its date fits between the ones before and after it."""
    order = _choose_order([e.day for e in entries], [])[0] or "dmy"
    days = [e.day.resolve(order, 2024) for e in entries]
    pairs = [(a, b) for a, b in pairwise(days) if a and b]
    if sum(a > b for a, b in pairs) > sum(a < b for a, b in pairs):
        days = days[::-1]
        entries = entries[::-1]
    # The longest run of dates in order is taken as right, and what falls outside it as doubtful.
    best: list[tuple[int, int]] = []
    for i, day in enumerate(days):
        length, link = 0, -1
        for j in range(max(0, i - 200), i):
            if day and days[j] and days[j] <= day and best[j][0] > length:
                length, link = best[j][0], j
        best.append((length + 1 if day else 0, link))
    fits = dict.fromkeys(map(id, entries), False)
    at = max(range(len(best)), key=lambda i: best[i][0]) if best else -1
    while at >= 0:
        fits[id(entries[at])] = True
        at = best[at][1]
    return fits


def _settled(lines: list[Line], doubts: list[Doubt], pictures: set[int], *options: Any) -> Reader:
    """Reads the lines, using the second reading of a number wherever that makes the balance or the dates agree."""
    def attempt() -> tuple[tuple[int, int], Reader]:
        reader = Reader(lines, *options)
        reader.read()
        reader.settle()
        return (sum(e.verified for e in reader.entries), sum(_orders(reader.entries).values())), reader

    score, reader = attempt()
    for doubt in doubts[:200]:
        if not _is_number(doubt.other):
            continue
        doubt.word.text, doubt.other = doubt.other, doubt.word.text
        better, other = attempt()
        if better > score:
            score, reader = better, other
        else:
            doubt.word.text, doubt.other = doubt.other, doubt.word.text
    fits = _orders(reader.entries)
    unsure = [(d, day) for d in doubts if (day := _read_day(d.word.text))]
    for e in reader.entries:
        if e.page not in pictures:
            continue
        if not e.verified and not e.check:
            e.check.append(UNPROVEN)
        if not e.dated and UNDATED not in e.check and e.words \
                and (_DATELIKE.fullmatch(e.words[0][2]) or e.words[0][2].lower() in _MONTHS):
            e.check.append(UNDATED)  # there was a date, but not one that makes sense
        if any(day == e.day and d.page == e.page and (not e.dated or abs(d.y - e.y) < 12) for d, day in unsure):
            e.check.append(UNSURE_DAY)
        elif not fits[id(e)]:
            e.check.append(UNORDERED)
    # A line with a date but no entry may have had an amount that couldn't be made out.
    told = {(n["page"], n["text"]) for n in reader.left_out}
    for line in lines if reader.entries else []:
        hit = _day_at(line.words, 0, line.size)
        if line.page in pictures and hit and len(line.words) > hit[1] + 1 and re.search(r"\d", line.words[-1].text) \
                and not _BALANCE_LINE.search(line.text) and (line.page, line.text[:200]) not in told \
                and not any(e.page == line.page and abs(e.y - line.y) < 1.2 * line.size for e in reader.entries):
            reader.left_out.append({"page": line.page, "text": line.text[:200]})
    return reader


def report(lines: list[Line], pages: list[Page]) -> str:
    """How the PDF is built, with its contents masked, for someone fixing the reader."""
    out = [f"OpenBloom {__version__}, PDF report. Letters are shown as x, digits as 9."]
    for number, p in enumerate(pages[:6], 1):
        out.append(f"Page {number}: {p.width:.0f}x{p.height:.0f} turned {p.turned}, letters {p.letters},"
                   f" unknown {p.unknown}, pictures {p.pictures} (largest {p.covered:.0%}), shapes {p.shapes},"
                   f" fields {p.fields}")
    for line in [n for n in lines if n.page <= 2][:60]:
        words = []
        for w in line.words:
            known = any(m.fullmatch(w.text) for role, m in _ROLES if role != "other")
            text = w.text if known else "".join(
                "9" if ch.isdigit() else ch if not ch.isalpha() else "x" if ch.isascii() else "ع"
                if "\u0600" <= ch <= "\u06ff" else "é" for ch in w.text)
            words.append(f"{w.x0:.0f}-{w.x1:.0f}:{text}")
        out.append(f"{line.page} y{line.y:.0f} s{line.size:.1f} " + " ".join(words))
    return "\n".join(out)


# Dates ----------------------------------------------------------------------------

_MONTHS = {name: n for n, names in enumerate([
    "january jan januar janvier janv enero ene gennaio gen janeiro januari",
    "february feb februar février févr fév febrero febbraio fevereiro fev februari",
    "march mar mär märz mrz mars marzo março maart mrt", "april apr avril avr abril abr aprile",
    "may mai mayo maggio mag maio mei", "june jun juni juin junio giugno giu junho",
    "july jul juli juillet juil julio luglio lug julho",
    "august aug août aoû agosto ago augustus",
    "september sept sep septembre septiembre settembre set setembro",
    "october oct oktober okt octobre octubre ottobre ott outubro out",
    "november nov novembre noviembre novembro",
    "december dec dezember dez décembre déc diciembre dic dicembre dezembro"], 1) for name in names.split()}
_NAME = r"([^\W\d_]{3,10})\.?"
_NUMERIC = re.compile(r"(\d{1,2})([/.\-])(\d{1,2})\2(\d{4}|\d{2})")
_ISO = re.compile(r"(\d{4})[/.\-](\d{1,2})[/.\-](\d{1,2})")
_DAY_NAME = re.compile(rf"(\d{{1,2}})(?:st|nd|rd|th)?[ \-/.]*{_NAME},?[ \-/.'’]*(\d{{4}}|\d{{2}})?", re.I)
_NAME_DAY = re.compile(rf"{_NAME}[ \-/]*(\d{{1,2}})(?:st|nd|rd|th)?(?:[, \-/]+(\d{{4}}))?", re.I)
_SHORT = re.compile(r"(\d{1,2})[/.\-](\d{1,2})[.]?")
_TIME = re.compile(r"\d{1,2}:\d{2}(:\d{2})?(am|pm)?|[ap]\.?m\.?", re.I)


@dataclass
class Day:
    """A date as printed. first and second still need the day/month order when it is written in numbers."""
    first: int
    second: int
    year: int | None
    numeric: bool

    def resolve(self, order: str, year: int | None = None) -> date | None:
        day, month = (self.second, self.first) if self.numeric and order == "mdy" else (self.first, self.second)
        y = self.year or year
        try:
            return date(y, month, day) if y else None
        except ValueError:
            return None

    def fits(self, order: str) -> bool:
        return self.resolve(order, 2024) is not None


def _read_day(text: str, short: bool = True) -> Day | None:
    text = text.strip(" ,;:")
    if m := _NUMERIC.fullmatch(text):
        y = int(m[4])
        found = Day(int(m[1]), int(m[3]), y + 2000 if y < 100 else y, True)
    elif m := _ISO.fullmatch(text):
        found = Day(int(m[3]), int(m[2]), int(m[1]), False)
    elif (m := _DAY_NAME.fullmatch(text)) and m[2].lower() in _MONTHS:
        y = int(m[3]) if m[3] else None
        found = Day(int(m[1]), _MONTHS[m[2].lower()], y + 2000 if y is not None and y < 100 else y, False)
    elif (m := _NAME_DAY.fullmatch(text)) and m[1].lower() in _MONTHS:
        found = Day(int(m[2]), _MONTHS[m[1].lower()], int(m[3]) if m[3] else None, False)
    elif short and (m := _SHORT.fullmatch(text)):
        found = Day(int(m[1]), int(m[2]), None, True)
    else:
        return None
    if found.year and not 1970 <= found.year <= 2100:
        return None
    return found if found.fits("dmy") or found.fits("mdy") else None


def _day_at(words: list[Word], start: int, size: float) -> tuple[Day, int] | None:
    """The date beginning at a word, and how many words it takes up."""
    for length in (3, 2, 1):
        part = words[start:start + length]
        if len(part) < length or any(b.x0 - a.x1 > 1.2 * size for a, b in pairwise(part)):
            continue
        found = _read_day(" ".join(w.text for w in part))
        if not found:
            continue
        after = words[start + length] if start + length < len(words) else None
        if length > 1 and re.fullmatch(r"\d\d", part[-1].text) and not part[0].text[0].isalpha() \
                and after and after.x0 - part[-1].x1 < 0.7 * size:
            continue  # "05 Apr 24 HIGH STREET": the 24 belongs to the shop
        return found, length
    return None


# Amounts --------------------------------------------------------------------------

_SIGN = r"[-−–+]"
_CURRENCY = r"(?:(?-i:[A-Z]{3})|Rs\.?|kr\.?|zł|[A-Z]{0,2}[^\w\s.,()+\-−–/#*:@%&'\"])"
_GROUPED = r"(?:\d{1,3}(?:,\d{2})*,\d{3}|\d{1,3}(?:[.'’ ]\d{3})+|\d+)"
_STRICT = {0: rf"{_GROUPED}(?:[.,]\d{{2}})?", 2: rf"{_GROUPED}[.,]\d{{2}}", 3: rf"{_GROUPED}[.,]\d{{3}}"}
_LOOSE = rf"{_GROUPED}(?:[.,]\d{{1,2}})?"


def _pattern(number: str) -> re.Pattern[str]:
    return re.compile(rf"(?P<a>\(?{_SIGN}?){_CURRENCY}?(?P<b>{_SIGN}?)(?P<n>{number})(?P<z>\)?{_SIGN}?)"
                      rf"(?P<m>CR|DR|C|D)?\.?", re.I)


@dataclass
class Money:
    value: Decimal
    mark: str  # "-", "+", "CR", "DR" or ""
    x0: float
    x1: float
    first: int  # which words of the line it came from
    last: int


def _number(text: str, decimals: int) -> Decimal:
    tail = re.search(r"[.,](\d+)$", text)
    # In a currency without decimals a last group of three is thousands; otherwise it is the decimals.
    if tail and (len(tail[1]) <= 2 or (decimals == 3 and len(tail[1]) == 3)):
        return Decimal(re.sub(r"\D", "", text[:tail.start()]) + "." + tail[1])
    return Decimal(re.sub(r"\D", "", text))


def _amounts(line: Line, start: int, pattern: re.Pattern[str], decimals: int) -> list[Money]:
    words, found = line.words, []
    i = start
    while i < len(words):
        first, text = i, words[i].text
        near = 0.6 * line.size
        # A sign, a currency or the thousands can stand a little apart from the number.
        while i + 1 < len(words) and words[i + 1].x0 - words[i].x1 < near and (
                re.fullmatch(rf"\(?{_SIGN}|{_SIGN}?{_CURRENCY}{_SIGN}?", text, re.I)
                or (re.fullmatch(r"\d{1,3}( \d{3})*", text) and re.match(r"\d{3}\b", words[i + 1].text)
                    and (first == start or words[first].x0 - words[first - 1].x1 > 1.2 * line.size))):
            i += 1
            text += (" " if text[-1].isdigit() else "") + words[i].text
        m = pattern.fullmatch(text)
        if not m:
            i = first + 1
            continue
        mark = (m["m"] or "").upper()
        mark = {"C": "CR", "D": "DR"}.get(mark, mark)
        end = words[i].x1
        signs = m["a"] + m["b"] + m["z"]
        if not mark and i + 1 < len(words) and words[i + 1].x0 - words[i].x1 < 2.5 * line.size \
                and re.fullmatch(r"\(?(cr|dr|c|d)\.?\)?", words[i + 1].text, re.I):
            i += 1
            mark = "CR" if "c" in words[i].text.lower() else "DR"
        if not mark:
            mark = "-" if re.search(r"[-−–(]", signs) else "+" if "+" in signs else ""
        found.append(Money(_number(m["n"], decimals), mark, words[first].x0, end, first, i))
        i += 1
    return found


# The table's heading --------------------------------------------------------------

_ROLES = [(role, re.compile(rf"(?<![^\W\d_])(?:{words})(?![^\W\d_])", re.I)) for role, words in [
    ("description", r"(?:payment|transaction) type and details"),
    ("amount", r"(?:debit|dr|withdrawals?|paid out|money out)\.?(?: ?\(dr\.?\))? ?(?:/|or|and|&) ?"
               r"(?:credit|cr|deposits?|paid in|money in)\.?(?: ?\(cr\.?\))?(?: amount)?"
               r"|(?:credit|cr|deposits?)\.?(?: ?\(cr\.?\))? ?(?:/|or|and|&) ?"
               r"(?:debit|dr|withdrawals?)\.?(?: ?\(dr\.?\))?(?: amount)?"),
    ("type", r"d ?/ ?c|c ?/ ?d|(?:transaction )?type"),
    ("other", r"value ?(?:date|dt)|post(?:ed|ing)? ?date|effective date|date (?:posted|processed)"
              r"|wertstellung|valuta|valeur|f\. ?valor"),
    ("description", r"(?:transaction|payment)? ?(?:description|details)|particulars|narration"
                    r"|(?:transaction )?remarks|merchant(?: name)?|payee|transactions?(?= *$)"
                    r"|buchungstext|verwendungszweck|concepto|erläuterung|vorgang"
                    r"|descripción|libellé|omschrijving|descrizione|descrição"),
    ("date", r"(?:transaction|trans|tran|txn|booking)?\.? ?(?:date|dt)|datum|buchungstag|fecha|data"),
    ("ref", r"(?:chq|cheque|check|ref|reference|instrument|utr)[ ./]*(?:(?:no|number|ref|reference|id)[ ./]*)*"),
    ("debit", r"withdrawals?|withdrawn|debits?|paid out|money out|payments?|spent|dr|soll|cargos?|débit|uscite|af"),
    ("credit", r"deposits?|deposited|credits?|paid in|money in|receipts?|received|cr|haben|abonos?|crédit|entrate|bij"),
    ("balance", r"balance|bal|saldo|solde|kontostand"),
    ("amount", r"amount|amt|betrag|importe|montant|bedrag|importo|valor")]]


@dataclass
class Column:
    role: str
    x0: float
    x1: float


def _heading(lines: list[Line]) -> list[Column] | None:
    """The columns, if these one to three lines are the heading of a table of entries."""
    cells: list[list[Word]] = []
    for n, line in enumerate(lines):
        phrases: list[list[Word]] = []
        for w in line.words:
            if phrases and w.x0 - phrases[-1][-1].x1 < 0.6 * line.size:
                phrases[-1].append(w)
            else:
                phrases.append([w])
        for phrase in phrases:
            over = [cell for cell in cells if min(phrase[-1].x1, max(w.x1 for w in cell))
                    - max(phrase[0].x0, min(w.x0 for w in cell)) > 0]
            if n and len(over) == 1:
                over[0].extend(phrase)
            else:
                cells.append(phrase)
    columns: list[Column] = []
    for cell in cells:
        text, spans = "", []
        for w in cell:
            spans.append((len(text), len(text) + len(w.text), w))
            text += w.text + " "
        hits: list[tuple[int, int, str]] = []
        for role, words in _ROLES:
            for m in words.finditer(text):
                if m.group().strip() and not any(m.start() < e and s < m.end() for s, e, _ in hits):
                    hits.append((m.start(), m.end(), role))
        hits.sort()
        if not hits:
            columns.append(Column("unknown", cell[0].x0, max(w.x1 for w in cell)))
        roles = [h[2] for h in hits]
        # "Withdrawal Amount" and "Balance Amount" are one column each, not two.
        hits = [h for i, h in enumerate(hits)
                if not (h[2] == "amount" and i and roles[i - 1] in ("debit", "credit", "balance"))]
        if len(hits) > 1 and all(h[2] == hits[0][2] for h in hits):
            hits = hits[:1]
        for start, end, role in hits:
            own = [w for s, e, w in spans if s < end and start < e] if len(hits) > 1 else cell
            columns.append(Column(role, min(w.x0 for w in own), max(w.x1 for w in own)))
    columns.sort(key=lambda col: col.x0)
    for role in ("date", "amount", "debit", "credit", "balance", "description"):
        same = [col for col in columns if col.role == role]
        # A second date is when the money moved; a second amount is usually the one in the account's currency.
        for col in (same[1:] if role in ("date", "description", "debit", "credit") else same[:-1]):
            col.role = "other"
    roles = {col.role for col in columns}
    if "description" not in roles:
        spare = [(b.x0 - a.x0, a) for a, b in pairwise(columns) if a.role == "unknown"]
        if spare:  # a heading in words we don't know: the widest such column holds the text
            max(spare, key=lambda p: p[0])[1].role = "description"
            roles.add("description")
    if "debit" in roles and "credit" in roles:
        for col in columns:
            col.role = "other" if col.role == "amount" else col.role
    # A lone "Payments" or "Credits" beside an amount is a word in some other heading.
    ok = "date" in roles and ("amount" in roles or {"debit", "credit"} <= roles) and len(roles - {"unknown"}) >= 3
    return columns if ok else None


def _known(columns: list[Column]) -> int:
    return len({k.role for k in columns} - {"unknown", "other"})


# Lines to entries -----------------------------------------------------------------

_BALANCE_LINE = re.compile(
    r"\b(opening|closing|previous|starting|start|ending|beginning|available|final)\b.{0,12}\bbalance\b"
    r"|\bbalance\b.{0,6}\b(brought|carried|forward|b/?f|c/?f)|\b(brought|carried) (forward|down)\b|\b[bc]/f\b"
    r"|^balance( on.*)?$|\b(anfangs|end|schluss)saldo\b|\bsaldo (inicial|final|anterior)\b"
    r"|\bsolde (initial|final|précédent)\b", re.I)
_OPENING = re.compile(
    r"opening|previous|start|beginning|brought|b/?f|forward|anfang|inicial|anterior|initial|précédent", re.I)
_TOTAL = re.compile(r"^(grand |sub ?-?)?totals?\b|\btotals?:?$|^page \d", re.I)
_SECTION = [(sign, re.compile(words, re.I)) for sign, words in [
    (1, r"^(deposits?|credits?|payments? (and|&|/|or) (other )?credits?|payments? received|money in|additions"
        r"|refunds)\b"),
    (-1, r"^(withdrawals?|debits?|purchases?"
         r"|(atm|electronic|other|card|online)[ &a-z]{0,20}(withdrawals?|debits?|purchases)"
         r"|checks? paid|fees?|interest charged|cash advances?|money out|transactions$)")]]


@dataclass
class Entry:
    page: int
    y: float
    day: Day
    words: list[tuple[float, float, str]]  # (order, x, text) of the description
    note: list[str]
    amount: Decimal | None  # with its sign once known, else the bare size
    known: bool
    mark: str
    balance: Decimal | None
    section: int
    dated: bool
    check: list[str] = field(default_factory=list)
    verified: bool = False


@dataclass
class _Row:
    line: Line
    day: Day | None
    moneys: dict[str, Money]
    words: list[Word]
    note: list[Word]
    side: str = ""  # from a separate Dr/Cr column


def _nearest(columns: list[Column], m: Money) -> Column:
    middle = (m.x0 + m.x1) / 2
    return min(columns, key=lambda k: (max(0.0, k.x0 - m.x1, m.x0 - k.x1),
                                       min(abs(k.x1 - m.x1), abs(k.x0 - m.x0), abs((k.x0 + k.x1) / 2 - middle))))


def _edges(rows: list[list[Money]]) -> list[tuple[int, float]]:
    """Right edges shared by many numbers: the columns of a table that has no heading."""
    groups: list[list[float]] = []
    for x in sorted(m.x1 for row in rows for m in row):
        if groups and x - groups[-1][-1] < 4:
            groups[-1].append(x)
        else:
            groups.append([x])
    return [(len(g), g[len(g) // 2]) for g in groups]


class Reader:
    def __init__(self, lines: list[Line], decimals: int, card: bool, unsigned: str) -> None:
        self.lines, self.decimals, self.card, self.unsigned = lines, decimals, card, unsigned
        self.entries: list[Entry] = []
        self.left_out: list[dict[str, Any]] = []
        self.opening: Decimal | None = None
        self.pattern = _pattern(_STRICT.get(decimals, _STRICT[2]))
        self.headed = False
        self.hint: Decimal | None = None  # an opening balance printed outside the table

    # Finding the tables

    def read(self) -> list[Entry]:
        self._tables()
        if not self.entries and self.headed and self.decimals:
            self.left_out, self.opening = [], None  # some banks leave ".00" off round amounts
            self.pattern = _pattern(_LOOSE)
            self._tables()
        if not self.entries:
            self.left_out, self.opening = [], None
            self.pattern = _pattern(_STRICT.get(self.decimals, _STRICT[2]))
            self._without_heading()
        hints = [found[0] for line in self.lines if _BALANCE_LINE.search(line.text) and _OPENING.search(line.text)
                 and len(found := _amounts(line, 0, self.pattern, self.decimals)) == 1]
        self.hint = _balance(hints[0]) if hints else None
        return self.entries

    def _tables(self) -> None:
        columns: list[Column] | None = None
        table: list[Line] = []
        section = 0
        i = 0
        while i < len(self.lines):
            line = self.lines[i]
            plain = not _amounts(line, 0, self.pattern, self.decimals)
            found = None
            if plain:
                best = -1
                for size in (1, 2, 3):
                    part = self.lines[i:i + size]
                    if len(part) < size or not self._may_head(part[-2:]):
                        break
                    if (cols := _heading(part)) and _known(cols) > best:
                        found, best, taken = cols, _known(cols), size
            if found:
                if columns:
                    self._rows(table, columns, section)
                columns, table, self.headed = found, [], True
                section = self._section_above(i)
                i += taken
                continue
            table.append(line)
            i += 1
        if columns:
            self._rows(table, columns, section)

    def _may_head(self, lines: list[Line]) -> bool:
        """Whether the last of these lines could belong to a heading together with the one above it."""
        line, above = lines[-1], lines[0]
        single = all(b.x0 - a.x1 < line.size for a, b in pairwise(line.words))
        if single and any(words.search(line.text) for _, words in _SECTION):
            return False  # "Deposits and other credits" names a part of the table, not a column
        return line is above or (line.page == above.page and above.y - line.y < 2.2 * above.size
                                 and not _amounts(line, 0, self.pattern, self.decimals)
                                 and not _day_at(line.words, 0, line.size))

    def _section_above(self, i: int) -> int:
        for line in reversed(self.lines[max(0, i - 3):i]):
            for sign, words in _SECTION:
                if words.search(line.text) and not _amounts(line, 0, self.pattern, self.decimals):
                    return sign
        return 0

    def _rows(self, lines: list[Line], columns: list[Column], section: int) -> None:
        date_col = next(k for k in columns if k.role == "date")
        money_cols = [k for k in columns if k.role in ("amount", "debit", "credit", "balance")]
        text_col = next((k for k in columns if k.role == "description"), None)
        type_col = next((k for k in columns if k.role == "type"), None)
        ref_col = next((k for k in columns if k.role == "ref" and text_col and k.x0 > text_col.x0), None)
        early_ref = next((k for k in columns if k.role == "ref" and text_col and k.x0 < text_col.x0), None)
        numbers_to = max((k.x1 for k in money_cols), default=0)
        others = [k for k in columns if k.role == "other"]
        # The first money column starts where the text columns before it stop.
        numbers_from = min((k.x0 for k in money_cols), default=0)
        read: list[tuple[Line, Day | None, int, int, list[Money]]] = []
        for line in lines:
            day, begin, end = None, 0, 0
            for n, w in enumerate(line.words):
                if w.x0 > max(date_col.x1, date_col.x0 + 3 * line.size) or n > 5:
                    break
                if w.x1 < date_col.x0 - 3 * line.size:
                    continue
                if hit := _day_at(line.words, n, line.size):
                    day, begin, end = hit[0], n, n + hit[1]
                    break
            read.append((line, day, begin, end, _amounts(line, end, self.pattern, self.decimals)))

        # Numbers inside a description don't line up with the column; real amounts do.
        placed = [[(m, _nearest(columns, m)) for m in r[4]] for r in read]
        usual: dict[int, tuple[str, float] | None] = {}
        for k in money_cols:
            mine = [m for r, p in zip(read, placed) for m, col in p if col is k and r[1]]
            best: tuple[int, str, float] = (0, "", 0)
            for edge in ("x1", "x0"):
                for m in mine:
                    x = getattr(m, edge)
                    n = sum(abs(getattr(o, edge) - x) < 3 for o in mine)
                    if n > best[0]:
                        best = (n, edge, x)
            usual[id(k)] = (best[1], best[2]) if best[0] >= max(3, 0.6 * len(mine)) else None

        rows: list[_Row] = []
        for (line, day, begin, end, _), where in zip(read, placed):
            moneys: dict[str, Money] = {}
            for m, k in where:
                if k not in money_cols:
                    continue
                rule = usual[id(k)]
                off = rule and abs(getattr(m, rule[0]) - rule[1]) > 2.5 * line.size
                if not day and max(k.x0 - m.x1, m.x0 - k.x1) > 4 * line.size:
                    continue
                if off and (m.x1 < numbers_from or not day):
                    continue
                if k.role in moneys and off:
                    continue
                moneys[k.role] = m  # the rightmost wins: words of the description come first
            used = {n for m in moneys.values() for n in range(m.first, m.last + 1)} | set(range(begin, end))
            row = _Row(line, day, moneys, [], [])
            for n, w in enumerate(line.words):
                if n in used:
                    continue
                if type_col and re.fullmatch(r"\(?(dr|cr|d|c|debit|credit)\.?\)?", w.text, re.I) \
                        and w.x1 > type_col.x0 - line.size and w.x0 < type_col.x1 + line.size:
                    row.side = "CR" if "c" in w.text.lower() else "DR"
                    continue
                in_date = w.x1 < max(date_col.x1, date_col.x0 + 4 * line.size) + line.size
                if (n < begin or in_date) and re.fullmatch(r"\d{1,6}[.)]?", w.text):
                    continue  # a row number, or a year that didn't fit beside its day
                if day and _TIME.fullmatch(w.text) and n <= end + 1:
                    continue
                if day and n >= end and w.x0 < numbers_from and _is_date_word(line, n, end):
                    continue  # the value date
                if any(w.x1 > k.x0 - line.size and w.x0 < k.x1 + line.size for k in others) and _read_day(w.text):
                    continue
                if re.fullmatch(rf"{_SIGN}+|\*+|{_CURRENCY}", w.text) \
                        and numbers_from - line.size <= w.x0 <= numbers_to + line.size:
                    continue  # a dash in an empty amount column
                if early_ref and w.x1 < text_col.x0 and w.x1 > early_ref.x0 - line.size and re.search(r"\d{3}", w.text):
                    row.note.append(w)
                    continue
                if text_col and text_col.x0 < numbers_from and w.x0 > numbers_to:
                    continue  # a branch code or mark after the last amount
                (row.note if ref_col and ref_col.x0 - line.size <= w.x0 < numbers_from else row.words).append(w)
            rows.append(row)
        self._group(rows, section, all(k.role != "amount" for k in money_cols), date_col.x1)

    # Rows to entries

    def _group(self, rows: list[_Row], section: int, two_columns: bool, margin: float) -> None:
        """An entry is one line with an amount, plus the lines of text that belong to it."""
        anchors: list[int] = []
        last_day: Day | None = None
        days: dict[int, tuple[Day, bool]] = {}
        sections: dict[int, int] = {}
        titles: set[int] = set()
        last_y: tuple[int, float] | None = None
        for i, row in enumerate(rows):
            text = " ".join(w.text for w in row.words)
            amounts = {k: m for k, m in row.moneys.items() if k != "balance"}
            if not row.moneys and not row.day:
                for sign, words in _SECTION:
                    if row.words and row.words[0].x0 < margin and words.search(text) and len(row.words) < 8 \
                            and not two_columns:
                        section = sign
                        titles.add(i)
            sections[i] = section
            if row.day:
                last_day = row.day
                last_y = (row.line.page, row.line.y)
            if _BALANCE_LINE.search(text) and row.moneys and (not amounts or "balance" not in row.moneys):
                if _OPENING.search(text) and self.opening is None and not anchors:
                    m = row.moneys.get("balance") or list(row.moneys.values())[-1]
                    self.opening = _balance(m)
                continue
            if not amounts:
                if row.day and row.moneys and "balance" in row.moneys and row.words:
                    self._leave(row)
                continue
            if not row.day:
                # An amount with no words is a row of totals, unless its date and text came just before.
                waiting = any(rows[j].day and not rows[j].moneys for j in range(anchors[-1] + 1 if anchors else 0, i))
                near = last_y and last_y[0] == row.line.page and last_y[1] - row.line.y < 6 * row.line.size
                worded = waiting or re.search(r"[^\W\d_]{2}", text)
                if not last_day or _TOTAL.search(text) or not near or not worded:
                    if last_day and not _TOTAL.search(text):
                        self._leave(row)
                    continue
            if row.day and _TOTAL.match(text) and len(row.words) == 1:
                self._leave(row)
                continue
            last_y = (row.line.page, row.line.y)
            days[i] = (last_day, bool(row.day))
            anchors.append(i)

        if not anchors:
            return
        owner: dict[int, int] = {}
        for a, b in zip([None, *anchors], [*anchors, None]):
            between = range((a if a is not None else -1) + 1, b if b is not None else len(rows))
            loose = list(between)
            split = next((i for i in loose if rows[i].day and not rows[i].moneys), None)
            if b is not None and split is not None:
                # The date came first and the amount on a later line.
                for i in loose:
                    if i >= split:
                        owner[i] = b
                loose = [i for i in loose if i < split]
                if not rows[b].day:
                    days[b] = (rows[split].day, True)
                end = None
            else:
                end = b
            chain = ([a] if a is not None else []) + loose + ([end] if end is not None else [])
            if not loose:
                continue
            gaps = [(rows[p].line.y - rows[q].line.y if rows[p].line.page == rows[q].line.page else math.inf, n)
                    for n, (p, q) in enumerate(pairwise(chain))]
            if a is not None and end is not None:
                widest = max(g for g, _ in gaps)
                cut = max(n for g, n in gaps if g >= widest - 0.5) + 1
                mine, theirs = chain[1:cut], chain[cut:-1]
            else:
                mine, theirs = (loose, []) if a is not None else ([], loose)
            for group, home, step in ((mine, a, 1), (theirs[::-1], b, -1)):
                at = home
                for i in group:
                    line = rows[i].line
                    gap = abs(rows[at].line.y - line.y)
                    if line.page != rows[at].line.page or gap > 1.9 * line.size \
                            or rows[i].moneys or i in titles \
                            or (step == -1 and gap > 1.3 * line.size):
                        break
                    owner[i] = home
                    at = i

        for i in anchors:
            row = rows[i]
            day, dated = days[i]
            parts = sorted([j for j, home in owner.items() if home == i] + [i])
            words = [(n, w.x0, w.text) for n, j in enumerate(parts) for w in rows[j].words]
            note = [w.text for j in parts for w in rows[j].note]
            get = row.moneys.get
            entry = Entry(row.line.page, row.line.y, day, words, note, None, False, "",
                          _balance(get("balance")) if get("balance") else None, sections[i], dated)
            debit, credit, amount = get("debit"), get("credit"), get("amount")
            if amount:
                entry.amount, entry.mark = amount.value, row.side or amount.mark
            else:
                out, into = debit.value if debit else Decimal(0), credit.value if credit else Decimal(0)
                entry.amount, entry.known = into - out, True
                if out and into:
                    entry.check.append(BOTH)
            if entry.amount:
                self.entries.append(entry)

    def _leave(self, row: _Row) -> None:
        self.left_out.append({"page": row.line.page, "text": row.line.text[:200]})

    def _without_heading(self) -> None:
        """No heading was recognised, so take lines that start with a date and end with amounts."""
        rows: list[tuple[Line, Day, int, list[Money]]] = []
        for line in self.lines:
            start = 1 if len(line.words) > 1 and re.fullmatch(r"\d{1,5}[.)]?", line.words[0].text) \
                and not _day_at(line.words, 0, line.size) else 0
            hit = _day_at(line.words, start, line.size)
            if hit and (found := _amounts(line, start + hit[1], self.pattern, self.decimals)):
                rows.append((line, hit[0], start + hit[1], found))
        edges = _edges([r[3] for r in rows])
        common = [x for n, x in edges if n >= max(2, 0.5 * len(rows))]
        for line, day, begin, found in rows:
            tail = [m for m in found
                    if m.last == len(line.words) - 1 or any(abs(m.x1 - x) < 5 for x in common)] or found[-1:]
            # Two columns that every line fills are an amount and the balance after it.
            has_balance = len(tail) > 1 and len(common) > 1
            balance = _balance(tail[-1]) if has_balance else None
            amount = next((m for m in reversed(tail[:-1]) if m.value), tail[0]) if has_balance else tail[-1]
            used = {n for m in tail for n in range(m.first, m.last + 1)}
            words = [(0, w.x0, w.text) for n, w in enumerate(line.words)
                     if n >= begin and n not in used and not _is_date_word(line, n, begin)]
            text = " ".join(w[2] for w in words)
            if _BALANCE_LINE.search(text):
                if _OPENING.search(text) and self.opening is None and not self.entries:
                    self.opening = _balance(tail[-1])
                continue
            if amount.value:
                self.entries.append(Entry(line.page, line.y, day, words, [], amount.value, False, amount.mark,
                                          balance, 0, True))
                if words:
                    self._continue_text(line, words)
                else:
                    self.entries[-1].check.append(WORDLESS)
            else:
                self.left_out.append({"page": line.page, "text": line.text[:200]})

    def _continue_text(self, line: Line, words: list[tuple[float, float, str]]) -> None:
        above, left = line, words[0][1]
        for n, below in enumerate(self.lines[self.lines.index(line) + 1:], 1):
            if below.page != above.page or above.y - below.y > 1.9 * line.size or below.words[0].x0 < left - line.size \
                    or _amounts(below, 0, self.pattern, self.decimals):
                return
            words += [(n, w.x0, w.text) for w in below.words]
            above = below

    # Which way the money went

    def settle(self) -> None:
        entries = self.entries
        marks = {e.mark for e in entries if not e.known}
        plus, minus = bool(marks & {"+", "CR"}), bool(marks & {"-", "DR"})
        for e in entries:
            if e.known or e.amount is None:
                continue
            sign = 0
            if e.mark == "DR":
                sign = -1
            elif e.mark in ("CR", "+"):
                sign = 1
            elif e.mark == "-":
                sign = 1 if self.card else -1  # card statements print purchases plain and payments with a minus
            elif self.unsigned:
                sign = 1 if self.unsigned == "in" else -1
            elif e.section and not plus and not minus:
                sign = e.section
            elif self.card:
                sign = -1
            elif plus != minus:
                sign = -1 if plus else 1  # only one direction is marked, so the plain ones are the other
            if sign:
                e.amount, e.known = e.amount * sign, True
        self._follow_balance()
        for e in entries:
            if not e.known:
                e.check.append(DIRECTION)
                e.amount = -(e.amount or Decimal(0))
            if not e.dated and not e.verified:
                e.check.append(UNDATED)

    def _follow_balance(self) -> None:
        """Balance before + amount = balance after. This proves amounts, and finds signs the text lacks."""
        if sum(e.balance is not None for e in self.entries) < 2:
            return
        best: tuple[int, list[tuple[list[Entry], Decimal]], int] = (-1, [], 1)
        for newest_first in (False, True):
            steps: list[tuple[list[Entry], Decimal]] = []
            before, group = self.opening, []
            for e in self.entries[::-1] if newest_first else self.entries:
                group.append(e)
                if e.balance is not None:
                    if before is not None:
                        steps.append((group, e.balance - before))
                    before, group = e.balance, []
            first = next(iter(self.entries[::-1] if newest_first else self.entries))
            if self.opening is None and self.hint is not None and first.balance is not None \
                    and abs(first.balance - self.hint) == abs(first.amount):
                steps.append(([first], first.balance - self.hint))
            for owed in ((1, -1) if self.card else (1,)):
                hits = 0
                for g, change in steps:
                    total = sum((e.amount for e in g), Decimal(0))
                    hits += change * owed == total if all(e.known for e in g) \
                        else len(g) == 1 and abs(change) == abs(total)
                if hits > best[0]:
                    best = (hits, steps, owed)
        for group, change in best[1]:
            change *= best[2]
            unknown = [e for e in group if not e.known]
            known = sum((e.amount for e in group if e.known), Decimal(0))
            if len(unknown) == 1 and abs(change - known) == unknown[0].amount:
                unknown[0].amount, unknown[0].known = change - known, True
                unknown = []
            if not unknown and sum((e.amount for e in group), Decimal(0)) == change:
                for e in group:
                    e.verified = True
            else:
                for e in group:
                    e.check.append(BROKEN)


def _balance(m: Money) -> Decimal:
    return -m.value if m.mark in ("-", "DR") else m.value


def _is_date_word(line: Line, n: int, after: int) -> bool:
    """Whether word n is part of a second date printed straight after the first."""
    start = after
    while start < len(line.words) and _TIME.fullmatch(line.words[start].text):
        start += 1
    hit = _day_at(line.words, start, line.size)
    return bool(hit) and start <= n < start + hit[1]


# Years and order of dates ---------------------------------------------------------


def _all_days(lines: list[Line]) -> list[list[Day]]:
    out = []
    for line in lines:
        text, found = line.text, []
        for pattern in (_NUMERIC, _ISO, _DAY_NAME, _NAME_DAY):
            for m in pattern.finditer(text):
                if (d := _read_day(m.group(), short=False)) and d.year:
                    found.append((m.start(), d))
        out.append([d for _, d in sorted(found, key=lambda f: f[0])])
    return out


def _choose_order(days: list[Day], others: list[Day]) -> tuple[str, bool]:
    """Day first or month first, and whether that is still open to doubt."""
    numeric = [d for d in days if d.numeric]
    if not numeric:
        return "", False
    fits = {o: sum(d.fits(o) for d in numeric) for o in ("dmy", "mdy")}
    if fits["dmy"] != fits["mdy"]:
        return max(fits, key=lambda o: fits[o]), False
    # Read the wrong way round, one month of entries scatters across the year.
    span = {}
    for o in fits:
        seen = [x for d in numeric if (x := d.resolve(o, 2024))]
        span[o] = (max(seen) - min(seen)).days if seen else 0
    if min(span.values()) * 3 < max(span.values()) and max(span.values()) > 60:
        return min(span, key=lambda o: span[o]), False
    # The statement's own dates, such as its period, are written in the same order.
    fits = {o: sum(d.fits(o) for d in others if d.numeric) for o in ("dmy", "mdy")}
    if fits["dmy"] != fits["mdy"]:
        return max(fits, key=lambda o: fits[o]), False
    return "dmy", True


def _period_end(lines: list[Line], order: str) -> date | None:
    """The end of the statement's period, for entries printed without a year."""
    every: list[date] = []
    for days in _all_days(lines):
        dates = [x for d in days if (x := d.resolve(order))]
        for a, b in pairwise(dates):
            if 5 <= (b - a).days <= 370:
                return b
        every += dates
    past = [d for d in every if d <= date.today()]
    return max(past) if past else None


def _why(pages: list[Page], recognised: bool) -> str:
    if recognised:
        return ("OpenBloom couldn’t find a list of entries in this PDF, and looking at its pages as pictures didn’t"
                " help. If your bank offers another kind of statement, use that instead.")
    letters, unknown = sum(p.letters for p in pages), sum(p.unknown for p in pages)
    if any(p.pictures or p.shapes for p in pages) \
            and (letters < 40 or (letters < 600 * len(pages) and max(p.covered for p in pages) > 0.3)):
        return ("The entries in this PDF seem to be a picture, not text. OpenBloom can recognise text in pictures, but"
                " that part isn’t installed or doesn’t run on this system. The guide to importing says what it needs.")
    if unknown > 0.2 * letters:
        return ("This PDF doesn’t say which letters it shows, so OpenBloom can’t read it. If your bank offers another"
                " kind of statement, use that instead.")
    return ("OpenBloom couldn’t find a list of entries in this PDF. If your bank also offers CSV, OFX, QFX or QIF, use"
            " that instead.")


def _is_picture(page: Page) -> bool:
    return page.letters < 40 and (page.covered > 0.3 or page.shapes > 300)


def read_pdf(raw: bytes, password: str = "", order: str | None = None, decimals: int = 2,
             card: bool = False, unsigned: str = "") -> dict[str, Any]:
    try:
        lines, pages = read_pages(raw, password)
    except Locked:
        return {"format": "pdf", "locked": True, "wrong_password": bool(password), "rows": [], "skipped": 0}
    reader = Reader(lines, decimals, card, unsigned)
    entries = reader.read()
    # Without any entries, look at every page: the letters may be missing, scrambled or just a cover sheet.
    seek = [n for n, p in enumerate(pages, 1)
            if (_is_picture(p) if entries else p.letters or p.pictures or p.shapes)]
    recognised: list[int] = []
    if seek and ocr.available():
        if len(seek) > ocr.MAX_PAGES:
            raise LedgerError(f"This PDF has more than {ocr.MAX_PAGES} pages of pictures. Import a shorter period.")
        found, doubts = {}, []
        for number, seen in _recognise(raw, password, seek).items():
            found[number], more = _seen_lines(number, *seen)
            doubts += more
        together = [n for number in range(1, len(pages) + 1)
                    for n in found.get(number, [k for k in lines if k.page == number])]
        recognised = seek
        reader = _settled(together, doubts, set(seek), decimals, card, unsigned)
        if reader.entries or not lines:
            lines = together
        entries = reader.entries
    else:
        reader.settle()
    if not entries:
        return {"format": "pdf", "unread": _why(pages, bool(recognised)), "report": report(lines, pages), "rows": [],
                "skipped": 0}
    guess, ambiguous = _choose_order([e.day for e in entries], [d for days in _all_days(lines) for d in days])
    chosen = order if order in ("dmy", "mdy") and guess else guess
    ends = _period_end(lines, chosen or "dmy") if any(e.day.year is None for e in entries) else None
    rows = []
    for e in entries:
        day = e.day.resolve(chosen, (ends or date.today()).year)
        if day and e.day.year is None and (day - (ends or date.today())).days > 7:
            day = e.day.resolve(chosen, day.year - 1)
        if not day:
            e.check.append("This date doesn’t exist.")
        text = " ".join(t for _, _, t in e.words).strip(" -–|:") or " ".join(e.note)
        amount = str(e.amount)
        row = {"date": day.isoformat() if day else "", "amount": amount, "description": text[:300],
               "memo": " ".join(e.note)[:200] if e.words else "", "page": e.page, "check": " ".join(e.check)}
        if e.balance is not None:  # the balance makes an entry unique even if its text is read differently later
            row["ref"] = f"pdf|{row['date']}|{abs(e.amount)}|{e.balance}"
        rows.append(row)
    return {"format": "pdf", "rows": rows, "skipped": 0, "order": chosen or None,
            "ambiguous_dates": ambiguous and order is None,
            "guessed_year": ends is None and any(e.day.year is None for e in entries),
            "unsigned": unsigned, "no_direction": bool(unsigned) or any(DIRECTION in e.check for e in entries),
            "verified": sum(e.verified for e in entries), "left_out": reader.left_out,
            "pictures": recognised, "pictures_unread": [] if recognised else seek}
