"""Drives the real interface. Needs `playwright install chromium`, or OPENBLOOM_CHROME set to a browser."""

import os
import re
import subprocess
import sys

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect
pytestmark = pytest.mark.browser


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch(executable_path=os.environ.get("OPENBLOOM_CHROME"),
                                  args=["--no-sandbox"] if hasattr(os, "geteuid") and os.geteuid() == 0 else [])
        except sync_api.Error as error:
            pytest.skip(f"No browser to test with: {error.message.splitlines()[0]}")
        yield b
        b.close()


@pytest.fixture
def page(browser, home):
    server = subprocess.Popen([sys.executable, "-u", "-m", "openbloom", "--no-browser", "--port", "8700"],
                              stdout=subprocess.PIPE, text=True, env={**os.environ, "OPENBLOOM_HOME": str(home)})
    url = re.search(r"http://\S+", server.stdout.readline()).group()
    from openbloom.cli import _wait
    assert _wait(url)
    context = browser.new_context(viewport={"width": 1440, "height": 900}, locale="en-US")
    page = context.new_page()
    problems, outside = [], []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" and "status of 4" not in m.text else None)
    page.on("request", lambda r: outside.append(r.url) if not r.url.startswith((url, "data:", "blob:")) else None)
    page.goto(url)
    yield page
    context.close()
    server.terminate()
    server.wait(10)
    assert problems == []
    assert outside == [], "the page asked for something outside this computer"


def start(page):
    page.get_by_role("button", name="Create my book").click()
    expect(page.get_by_role("heading", name="What do you have today?")).to_be_visible()


def test_first_month(page, tmp_path):
    start(page)
    page.get_by_label("Checking balance").fill("1000")
    page.get_by_role("button", name="Save balances").click()
    expect(page.get_by_text("$1,000.00", exact=True).first).to_be_visible()

    page.get_by_role("button", name="Add", exact=True).click()
    page.get_by_label("Amount in USD").fill("45.50")
    page.get_by_label("What was it for?").fill("Greenfield Market")
    page.get_by_label("Category").select_option(label="Groceries")
    page.locator("dialog").get_by_role("button", name="Add", exact=True).click()
    expect(page.locator(".figure-big", has_text="$954.50")).to_be_visible()

    page.goto(page.url.split("#")[0] + "#/budget")
    page.get_by_label("Plan for Groceries").fill("40")
    page.get_by_label("Plan for Groceries").press("Tab")
    expect(page.get_by_text("$5.50 over")).to_be_visible()

    page.goto(page.url.split("#")[0] + "#/import")
    statement = tmp_path / "bank.csv"
    statement.write_text("Date,Description,Amount\n2026-01-20,GREENFIELD MARKET 12,-20.00\n2026-01-21,Refund,5\n")
    page.locator("input[type=file]").first.set_input_files(statement)
    expect(page.locator("tbody select").first).to_contain_text("Groceries")
    assert page.locator("tbody select").first.input_value() != ""  # learned from the entry above
    page.get_by_role("button", name="Add 2 entries").click()
    expect(page.get_by_text("GREENFIELD MARKET 12")).to_be_visible()
    expect(page.locator(".figure-big")).to_have_text("$939.50")


def test_pdf_statement(page, tmp_path):
    from .test_pdf import draw

    start(page)
    page.goto(page.url.split("#")[0] + "#/import")
    rows = [(740, {40: "Date", 100: "Description", 300: "Debit", 400: "Credit", 500: "Balance"}),
            (725, {40: "13/04/2026", 100: "OPENING BALANCE", -530: "100.00"}),
            (710, {40: "13/04/2026", 100: "GREENFIELD MARKET", -325: "10.00", -530: "90.00"}),
            (695, {40: "14/04/2026", 100: "TEA HOUSE", -325: "7.00", -530: "75.00"}),
            (680, {40: "15/04/2026", 100: "REFUND", -430: "5.00", -530: "80.00"})]
    statement = tmp_path / "statement.pdf"
    statement.write_bytes(draw(rows, password="secret"))  # noqa: S106
    page.locator("input[type=file]").first.set_input_files(statement)
    page.get_by_label("This PDF needs a password").fill("secret")
    page.get_by_role("button", name="Open", exact=True).click()

    expect(page.get_by_text("2 of 3 amounts agree")).to_be_visible()
    expect(page.get_by_text("1 line needs a look")).to_be_visible()
    expect(page.get_by_role("button", name="Add 2 entries")).to_be_visible()
    page.get_by_label("Amount").nth(1).fill("-15")
    page.get_by_label("Add TEA HOUSE").check()
    page.get_by_role("button", name="Add a missing line").click()
    expect(page.get_by_role("button", name="Add 4 entries")).to_be_disabled()
    page.get_by_label("Description").last.fill("Bank fee")
    page.get_by_label("Amount").last.fill("-1")
    page.get_by_role("button", name="Add 4 entries").click()
    expect(page.get_by_text("Bank fee")).to_be_visible()
    expect(page.locator(".figure-big")).to_have_text("−$21.00")


def test_pdf_that_cannot_be_read(page, tmp_path):
    from .test_pdf import draw

    start(page)
    page.goto(page.url.split("#")[0] + "#/import")
    letter = tmp_path / "letter.pdf"
    letter.write_bytes(draw([(700, {40: "Dear Example, this letter is about 41.20 and holds no entries at all."})]))
    page.locator("input[type=file]").first.set_input_files(letter)
    expect(page.get_by_text("couldn’t find a list of entries")).to_be_visible()
    page.get_by_text("Help get this kind of PDF read").click()
    expect(page.get_by_label("Report")).to_have_value(re.compile("99.99"))


def test_pdf_made_of_pictures(page, tmp_path):
    from openbloom.ledger import ocr

    from .test_pdf import INDIA, draw, photograph
    if not ocr.available():
        pytest.skip("text recognition isn't made for this system")
    start(page)
    page.goto(page.url.split("#")[0] + "#/import")
    scan = tmp_path / "scan.pdf"
    scan.write_bytes(photograph(draw(INDIA)))
    page.locator("input[type=file]").first.set_input_files(scan)
    expect(page.get_by_text("A page of this PDF is a picture")).to_be_visible(timeout=20000)
    expect(page.get_by_text("no balance confirms the amount")).to_be_visible()
    expect(page.get_by_role("button", name="Add 1 entry")).to_be_enabled()
    page.screenshot(path=tmp_path / "scan.png", full_page=True)


def test_split_edit_and_reconcile(page):
    start(page)
    page.goto(page.url.split("#")[0] + "#/accounts")
    page.get_by_role("button", name="Add entry").click()
    page.get_by_role("button", name="Split across categories").click()
    page.get_by_label("Description").fill("Big shop")
    page.get_by_label("Account 1").select_option(label="Checking")
    page.get_by_label("Amount 1").fill("-100")
    page.get_by_label("Account 2").select_option(label="Groceries")
    page.get_by_label("Amount 2").fill("70")
    expect(page.get_by_role("button", name="Add entry").last).to_be_disabled()
    page.get_by_role("button", name="Add line").click()
    expect(page.get_by_label("Amount 3")).to_have_value("30")
    page.get_by_label("Account 3").select_option(label="Shopping")
    page.locator("dialog").get_by_role("button", name="Add entry").click()
    expect(page.get_by_text("2 accounts")).to_be_visible()

    page.get_by_role("button", name="Match to a statement").click()
    page.get_by_label("Tick as on the statement").click()
    page.get_by_label("Balance on your statement").fill("-100")
    expect(page.get_by_text("it matches")).to_be_visible()
    page.get_by_role("button", name="Finish").click()
    expect(page.get_by_label("Matched to a statement")).to_be_visible()

    page.get_by_role("button", name="Big shop").click()
    page.get_by_role("button", name="Delete entry").click()
    page.get_by_role("button", name="Yes, delete this entry").click()
    expect(page.get_by_text("No entries yet")).to_be_visible()


def test_trade_without_market_data(page):
    start(page)
    page.goto(page.url.split("#")[0] + "#/investments")
    page.get_by_role("button", name="Record a trade").first.click()
    page.get_by_label("Ticker symbol").fill("ACME")
    page.get_by_label("Shares").fill("4")
    page.get_by_label("Price each").fill("25")
    page.get_by_role("button", name="Add purchase").click()
    expect(page.get_by_role("cell", name="$100.00").first).to_be_visible()
    page.get_by_role("button", name="Terminal").click()
    expect(page.get_by_role("heading", name="Turn on market data")).to_be_visible()


def test_every_terminal_function(page):
    page.get_by_role("button", name="Look around with a demo").click()
    expect(page.locator(".bloom")).to_be_visible(timeout=15000)
    page.get_by_role("button", name="Terminal", exact=True).click()
    expect(page.locator("canvas").first).to_be_visible()
    command = page.get_by_role("combobox", name="Command")
    first = page.locator(".panel").first

    def run(text, wait):
        page.keyboard.press("/")
        command.fill(text)
        command.press("Enter")
        expect(first.locator(".panel-body")).to_contain_text(wait)

    for text, wait in {
        "FERN DES": "Fernwood Foods", "FA": "Net Income", "CN": "Demo wire", "ANR": "average target", "OMON": "Strike",
        "DVD": "Latest payments", "HDS": "Imaginary Index Trust", "HP": "Volume", "TREND": "This describes past prices",
        "FERN LUMA TIDE COMP": "Deepest fall", "CORR": "Daily moves", "WEI": "Demo World Index",
        "SECT": "Technology", "MOST": "Volume", "FXC": "EUR", "CMDTY": "Demo gold", "CRYP": "Demo coin",
        "RATE": "10 years", "W": "Tidewater Bank", "ALRT": "Tell me when", "PORT": "Do my holdings move together?",
        "HELP": "$W", "LUMA GP": "Close"}.items():
        run(text, wait)
    # A linked panel follows the security.
    expect(page.locator(".panel").nth(1).get_by_role("heading")).to_contain_text("LUMA")
    run("NOPE DES", "has no NOPE")
    page.get_by_role("button", name="Leave the demo").click()
    expect(page.get_by_role("button", name="Create my book")).to_be_visible()


def test_small_screen_has_no_sideways_scroll(page):
    page.get_by_role("button", name="Look around with a demo").click()
    expect(page.locator(".bloom")).to_be_visible(timeout=15000)
    page.set_viewport_size({"width": 390, "height": 800})
    for route in ("overview", "accounts", "budget", "investments", "goals", "reports", "import", "settings",
                  "terminal"):
        page.goto(page.url.split("#")[0] + f"#/{route}")
        page.wait_for_timeout(400)
        width = page.evaluate("document.documentElement.scrollWidth")
        assert width <= 390, f"{route} is {width}px wide"
