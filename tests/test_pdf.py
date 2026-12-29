"""PDF statements. Every statement here is invented and drawn by the test; never add a real one."""

import io
import re
from decimal import Decimal

import pypdfium2 as pdfium
import pytest
from reportlab.lib import pdfencrypt
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from openbloom.ledger import importers as im
from openbloom.ledger import ocr, pdf
from openbloom.ledger.money import LedgerError


def draw(*pages, password=None, rotate=0, watermark=False, size=9, font="Helvetica"):
    """A PDF from pages of (y, {x: text}). A negative x is a right edge, as banks print amounts."""
    out = io.BytesIO()
    canvas = Canvas(out, pagesize=(595, 842), pageCompression=0,
                    encrypt=password and pdfencrypt.StandardEncryption(password,
        strength=128))
    for page in pages:
        if rotate == 90:
            canvas.setPageSize((842, 595))
            canvas.setPageRotation(90)
            canvas.translate(842, 0)
            canvas.rotate(90)
        if watermark:
            canvas.saveState()
            canvas.translate(200, 300)
            canvas.rotate(45)
            canvas.setFont("Helvetica", 60)
            canvas.drawString(0, 0, "SPECIMEN 12.34")
            canvas.restoreState()
        canvas.setFont(font, size)
        for y, cells in page:
            for x, text in cells.items():
                (canvas.drawRightString if x < 0 else canvas.drawString)(abs(x), y, text)
        canvas.showPage()
    canvas.save()
    return out.getvalue()


def photograph(raw, side=0, dpi=150):
    """The same statement as pictures of its pages, like a scan."""
    pages = [p.render(scale=dpi / 72).to_pil().convert("L").rotate(side, expand=True) for p in pdfium.PdfDocument(raw)]
    out = io.BytesIO()
    pages[0].save(out, "PDF", save_all=True, append_images=pages[1:], resolution=dpi)
    return out.getvalue()


def read(raw, **options):
    return im.read_statement("statement.pdf", raw, **options)


def brief(result):
    return [(r["date"], r["amount"], r["description"]) for r in result["rows"]]


def checks(result):
    return [bool(r["check"]) for r in result["rows"]]


INDIA = [
    (800, {40: "EXAMPLE BANK", 300: "Statement from 01/04/2026 to 30/04/2026"}),
    (780, {40: "Account No : 00001234567890", 300: "IFSC : EXMP0000001"}),
    (740, {40: "Date", 100: "Narration", 270: "Chq./Ref.No.", 345: "Value Dt", 390: "Withdrawal Amt.",
           468: "Deposit Amt.", 525: "Closing Balance"}),
    (725, {40: "01/04/26", 100: "UPI-TEA STALL-tea@example", 270: "0000409112345", 345: "01/04/26", -455: "120.00",
           -590: "1,24,880.00"}),
    (715, {100: "PAYMENT 12.50 FROM PHONE"}),
    (700, {40: "02/04/26", 100: "SALARY EXAMPLE LTD", 270: "0000409112399", 345: "02/04/26", -520: "1,00,000.50",
           -590: "2,24,880.50"}),
]
INDIA_2 = [
    (740, {40: "Date", 100: "Narration", 270: "Chq./Ref.No.", 345: "Value Dt", 390: "Withdrawal Amt.",
           468: "Deposit Amt.", 525: "Closing Balance"}),
    (725, {40: "03/04/26", 100: "RENT APRIL", 270: "0000409112400", 345: "03/04/26", -455: "25,000.00",
           -590: "1,99,880.50"}),
    (690, {40: "STATEMENT SUMMARY :-"}),
    (680, {40: "Opening Balance", 200: "Debits", 300: "Credits", 400: "Closing Bal"}),
    (670, {40: "1,25,000.00", 200: "25,120.00", 300: "1,00,000.50", 400: "1,99,880.50"}),
]


@pytest.mark.parametrize("how", [{}, {"rotate": 90}, {"watermark": True}])
def test_separate_columns_two_pages_and_wrapped_text(how):
    r = read(draw(INDIA, INDIA_2, **how))
    assert brief(r) == [("2026-04-01", "-120.00", "UPI-TEA STALL-tea@example PAYMENT 12.50 FROM PHONE"),
                        ("2026-04-02", "100000.50", "SALARY EXAMPLE LTD"), ("2026-04-03", "-25000.00", "RENT APRIL")]
    assert r["rows"][0]["memo"] == "0000409112345" and r["rows"][2]["page"] == 2
    assert not any(checks(r)[1:]) and r["verified"] >= 2 and not r["ambiguous_dates"]


def test_a_wrong_or_missing_line_is_marked():
    page = [(740, {40: "Date", 100: "Description", 300: "Debit", 400: "Credit", 500: "Balance"}),
            (725, {100: "Opening balance", -530: "100.00"}),
            (710, {40: "13/04/2026", 100: "Shop", -325: "10.00", -530: "90.00"}),
            (695, {40: "14/04/2026", 100: "Shop", -325: "10.00", -530: "70.00"}),
            (680, {40: "15/04/2026", 100: "Refund", -430: "5.00", -530: "75.00"})]
    r = read(draw(page))
    assert [x["amount"] for x in r["rows"]] == ["-10.00", "-10.00", "5.00"]
    assert checks(r) == [False, True, False] and r["verified"] == 2


def test_date_printed_once_a_day():
    page = [(760, {40: "1 March to 31 March 2026"}),
            (740, {40: "Date", 90: "Payment type and details", 330: "Paid out", 420: "Paid in", 510: "Balance"}),
            (725, {90: "BALANCE BROUGHT FORWARD", -540: "500.00"}),
            (710, {40: "02 Mar 26", 90: "VIS EXAMPLE CAFE"}), (699, {90: "LONDON", -365: "4.50"}),
            (688, {90: "DD EXAMPLE ENERGY", -365: "60.00", -540: "435.50"}),
            (677, {40: "05 Mar 26", 90: "CR EXAMPLE LTD", -450: "1,000.00"}),
            (666, {90: "BP LANDLORD", -365: "700.00", -540: "735.50"}),
            (655, {90: "BALANCE CARRIED FORWARD", -540: "735.50"})]
    r = read(draw(page))
    assert brief(r) == [("2026-03-02", "-4.50", "VIS EXAMPLE CAFE LONDON"), ("2026-03-02", "-60.00",
                        "DD EXAMPLE ENERGY"),
                        ("2026-03-05", "1000.00", "CR EXAMPLE LTD"), ("2026-03-05", "-700.00", "BP LANDLORD")]
    assert not any(checks(r)) and r["verified"] == 4


CARD = [(780, {40: "Opening/Closing Date 12/11/25 - 01/10/26", 300: "Payment Due Date 02/05/26"}),
        (740, {40: "Date of"}), (729, {40: "Transaction Date", 150: "Merchant Name or Transaction Description",
                                       480: "$ Amount"}),
        (710, {40: "PAYMENTS AND OTHER CREDITS"}), (695, {40: "12/20", 150: "Payment Thank You", -520: "-500.00"}),
        (680, {40: "PURCHASE"}), (665, {40: "12/28", 150: "EXAMPLE BOOKS 24", -520: "31.20"}),
        (650, {40: "01/03", 150: "EXAMPLE AIR", -520: "1,031.20"}), (630, {40: "Total fees charged in 2026",
                                                                           -520: "0.00"})]


def test_card_without_years():
    r = read(draw(CARD), card=True)
    assert brief(r) == [("2025-12-20", "500.00", "Payment Thank You"), ("2025-12-28", "-31.20", "EXAMPLE BOOKS 24"),
                        ("2026-01-03", "-1031.20", "EXAMPLE AIR")]
    assert not any(checks(r)) and not r["guessed_year"]


def test_deposits_and_withdrawals_in_sections():
    heading = {40: "Date", 100: "Description", 480: "Amount"}
    page = [(780, {40: "for March 1, 2026 to March 31, 2026"}),
            (750, {40: "Deposits and other additions"}), (735, heading),
            (720, {40: "03/02/26", 100: "EXAMPLE PAYROLL", -515: "900.00"}),
            (705, {40: "Total deposits and other additions", -515: "$900.00"}),
            (680, {40: "Withdrawals and other subtractions"}), (665, heading),
            (650, {40: "03/14/26", 100: "EXAMPLE GYM", -515: "30.00"})]
    r = read(draw(page))
    assert brief(r) == [("2026-03-02", "900.00", "EXAMPLE PAYROLL"), ("2026-03-14", "-30.00", "EXAMPLE GYM")]
    assert not any(checks(r))


def test_dr_cr_beside_the_amount_newest_first():
    page = [(740, {30: "Sl. No.", 80: "Transaction Date", 180: "Description", 370: "Amount", 430: "Dr / Cr",
                   490: "Balance"}),
            (725, {30: "1", 80: "09-Apr-2026", 180: "UPI/EXAMPLE/42", -410: "250.00", 435: "DR", -530: "750.00",
                   535: "CR"}),
            (710, {30: "2", 80: "08-Apr-2026", 180: "NEFT EXAMPLE", -410: "900.00", 435: "CR", -530: "1,000.00",
                   535: "CR"})]
    r = read(draw(page))
    assert brief(r) == [("2026-04-09", "-250.00", "UPI/EXAMPLE/42"), ("2026-04-08", "900.00", "NEFT EXAMPLE")]
    assert not any(checks(r)) and r["verified"] == 1


def test_decimal_commas():
    page = [(760, {40: "Kontoauszug 01.03.2026 - 31.03.2026"}), (740, {40: "Datum", 100: "Buchungstext",
                                                                       450: "Betrag EUR"}),
            (725, {40: "02.03.", 100: "Miete", -500: "1.250,00-"}), (710, {40: "05.03.", 100: "Gehalt",
                                                                           -500: "2 900,50+"})]
    assert brief(read(draw(page))) == [("2026-03-02", "-1250.00", "Miete"), ("2026-03-05", "2900.50", "Gehalt")]


def test_no_heading_uses_the_balance_for_direction():
    page = [(760, {40: "Example Bank"}), (740, {40: "13 Apr 2026", 120: "Card payment", -450: "20.00", -540: "80.00"}),
            (725, {40: "14 Apr 2026", 120: "Transfer", -450: "50.00", -540: "130.00"}),
            (710, {40: "15 Apr 2026", 120: "Card payment", -450: "30.00", -540: "100.00"})]
    r = read(draw(page))
    assert [x["amount"] for x in r["rows"]] == ["-20.00", "50.00", "-30.00"]
    assert checks(r) == [True, False, False]


def test_unknown_direction_is_asked_for():
    page = [(760, {40: "Recent activity in my account"}), (740, {40: "Date", 120: "Details", 420: "Amount"}),
            (725, {40: "13/04/2026", 120: "Shop", -450: "20.00"}), (710, {40: "14/04/2026", 120: "Shop", -450: "5.00"})]
    r = read(draw(page))
    assert r["no_direction"] and all(checks(r))
    r = read(draw(page), unsigned="in")
    assert not any(checks(r)) and [x["amount"] for x in r["rows"]] == ["20.00", "5.00"]


def test_text_centred_beside_its_amount():
    page = [(740, {40: "Date", 100: "Description", 300: "Debit", 400: "Credit", 500: "Balance"})]
    for n, y in enumerate((710, 675, 640)):
        page += [(y + 5, {100: f"FIRST{n}"}), (y, {40: f"1{n + 3}/04/2026", -325: "10.00", -530: f"{90 - 10 * n}.00"}),
                 (y - 5, {100: f"SECOND{n}"})]
    assert [x["description"] for x in read(draw(page))["rows"]] == [f"FIRST{n} SECOND{n}" for n in range(3)]


def test_date_wrapped_onto_two_lines():
    page = [(740, {40: "Txn Date", 100: "Description", 300: "Debit", 400: "Credit", 500: "Balance"}),
            (725, {40: "1 Apr", 100: "TO TRANSFER", -325: "500.00", -530: "9,500.00"}), (714, {40: "2026",
                                                                                               100: "UPI EXAMPLE"}),
            (690, {40: "2 Apr", 100: "BY TRANSFER", -430: "100.00", -530: "9,600.00"}), (679, {40: "2026",
                                                                                               100: "NEFT"}),
            (600, {40: "Statement printed 5 May 2026"})]
    assert brief(read(draw(page))) == [("2026-04-01", "-500.00", "TO TRANSFER UPI EXAMPLE"),
                                       ("2026-04-02", "100.00", "BY TRANSFER NEFT")]


def test_yen_have_no_decimals():
    page = [(740, {40: "Date", 100: "Description", 300: "Debit", 400: "Credit", 500: "Balance"}),
            (725, {40: "2026-04-13", 100: "Shop", -325: "1,250", -530: "98,750"}),
            (710, {40: "2026-04-14", 100: "Pay", -430: "200,000", -530: "298,750"})]
    r = read(draw(page), decimals=0)
    assert [Decimal(x["amount"]) for x in r["rows"]] == [-1250, 200000] and r["verified"] == 1


def test_password():
    raw = draw(INDIA, password="secret")  # noqa: S106
    assert read(raw)["locked"] and not read(raw)["wrong_password"]
    assert read(raw, password="nope")["wrong_password"]  # noqa: S106
    assert len(read(raw, password="secret")["rows"]) == 2  # noqa: S106


def test_font_that_states_a_wrong_height():
    pdfmetrics.registerFont(TTFont("Vera", "Vera.ttf"))
    raw = draw(INDIA, INDIA_2, font="Vera", size=6)
    tall = re.sub(rb"/Ascent \d+", b"/Ascent 3000", re.sub(rb"/Descent -?\d+", b"/Descent -2000", raw))
    assert tall != raw and brief(read(tall)) == brief(read(raw)) and len(read(tall)["rows"]) == 3


def test_entries_held_in_form_fields():
    out = io.BytesIO()
    canvas = Canvas(out)
    for x, text in {40: "Date", 120: "Description", 300: "Debit", 400: "Credit", 500: "Balance"}.items():
        canvas.drawString(x, 700, text)
    for y, day, balance in ((680, "13/04/2026", "90.00 Cr"), (660, "14/04/2026", "80.00 Cr")):
        for x, text in {40: day, 120: "TEA HOUSE", 300: "10.00", 500: balance}.items():
            canvas.acroForm.textfield(value=text, x=x, y=y, width=78, height=16, fontSize=9, name=f"{x}-{y}")
    canvas.save()
    assert brief(read(out.getvalue())) == [("2026-04-13", "-10.00", "TEA HOUSE"), ("2026-04-14", "-10.00", "TEA HOUSE")]


recognises = pytest.mark.skipif(not ocr.available(), reason="text recognition isn't made for this system")


@recognises
@pytest.mark.parametrize("side", [0, 90])
def test_pages_that_are_pictures(side):
    r = read(photograph(draw(INDIA, INDIA_2), side))
    assert [(a, b) for a, b, _ in brief(r)] == [
        ("2026-04-01", "-120.00"), ("2026-04-02", "100000.50"), ("2026-04-03", "-25000.00")]
    assert "SALARY EXAMPLE LTD" in r["rows"][1]["description"]
    assert r["pictures"] == [1, 2] and checks(r) == [True, False, False]


@recognises
def test_a_picture_is_marked_where_the_balance_does_not_prove_it():
    r = read(photograph(draw([(700, {40: "Date", 120: "Description", 300: "Debit", 400: "Credit"}),
                              (680, {40: "13/04/2026", 120: "TEA HOUSE", -330: "10.00"}),
                              (660, {40: "14/04/2026", 120: "BOOK SHOP", -330: "12.50"})])))
    assert [(a, b) for a, b, _ in brief(r)] == [("2026-04-13", "-10.00"), ("2026-04-14", "-12.50")]
    assert checks(r) == [True, True] and r["verified"] == 0


@recognises
def test_one_picture_among_pages_of_text():
    scanned, typed = pdfium.PdfDocument(photograph(draw(INDIA))), pdfium.PdfDocument(draw(INDIA_2))
    scanned.import_pages(typed)
    out = io.BytesIO()
    scanned.save(out)
    r = read(out.getvalue())
    assert len(r["rows"]) == 3 and r["pictures"] == [1] and r["verified"] == 2


def test_two_readings_of_a_number_are_settled_by_the_balance():
    def seen(day, amount, balance):
        return [ocr.Seen(t, 90, x, x + 9 * len(t), y, 14) for y, row in (
            (100, {40: "Date", 200: "Details", 500: "Debit", 650: "Credit", 800: "Balance"}),
            (140, {40: "13/04/2026", 200: "TEA", 500: "10.00", 800: "90.00"}),
            (180, {40: day, 200: "BOOKS", 500: amount, 800: balance}),
            (220, {40: "15/04/2026", 200: "MILK", 500: "5.00", 800: "70.00"})) for x, t in row.items()]

    first, second = seen("14/04/2026", "16.00", "75.00"), seen("19/04/2026", "15.00", "75.00")
    lines, doubts = pdf._seen_lines(1, 2, 1600, first, second)
    reader = pdf._settled(lines, doubts, {1}, 2, False, "")
    assert [str(e.amount) for e in reader.entries] == ["-10.00", "-15.00", "-5.00"]
    assert [e.verified for e in reader.entries] == [False, True, True]
    assert [e.check for e in reader.entries] == [[pdf.UNPROVEN], [pdf.UNSURE_DAY], []]


def test_a_picture_without_the_recogniser(monkeypatch):
    monkeypatch.setattr(ocr, "available", lambda: False)
    assert "isn’t installed" in read(photograph(draw(INDIA)))["unread"]


def test_refusals():
    assert "couldn’t find" in read(draw([]))["unread"]
    r = read(draw([(700, {40: "Dear Example, your Balance is 41.20. This letter holds no entries at all."})]))
    assert "couldn’t find" in r["unread"] and "Balance" in r["report"]
    assert "Example" not in r["report"] and "41.20" not in r["report"] and "99.99" in r["report"]
    with pytest.raises(LedgerError, match="damaged"):
        read(b"%PDF-1.7 broken")


def test_reading_twice_finds_doubles(ledger):
    checking = ledger.find("Assets", "Checking")
    raw = draw(INDIA, INDIA_2)
    assert im.commit(ledger, checking, im.suggest(ledger, checking, read(raw)["rows"]))["added"] == 3
    assert all(r["duplicate"] for r in im.suggest(ledger, checking, read(raw)["rows"]))
