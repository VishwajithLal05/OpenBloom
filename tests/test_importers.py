import gzip
import sqlite3
from decimal import Decimal

import pytest

from openbloom.ledger import importers as im
from openbloom.ledger.money import LedgerError
from openbloom.ledger.reports import Reports

from .conftest import TODAY


@pytest.mark.parametrize(("text", "value"), [
    ("1,234.56", "1234.56"), ("1.234,56", "1234.56"), ("(12.00)", "-12.00"), ("12.00-", "-12.00"),
    ("$ -5", "-5"), ("1,234", "1234"), ("12,5", "12.5"), ("₹1,00,000.50", "100000.50"), ("9.99 DR", "-9.99")])
def test_amounts(text, value):
    assert im.parse_amount(text) == Decimal(value)


def test_csv_with_preamble_and_debit_credit():
    r = im.read_statement("a.csv", b"Account,123\nPeriod,May\nDate,Details,Debit,Credit,Balance\n"
                          b"25/05/2026,Shop,12.50,,100\n26/05/2026,Pay,,900,1000\nTotal,,,,\n")
    assert [(x["date"], x["amount"]) for x in r["rows"]] == [("2026-05-25", "-12.50"), ("2026-05-26", "900")]
    assert r["skipped"] == 1 and not r["ambiguous_dates"]


def test_ambiguous_dates_are_flagged_and_can_be_set():
    raw = b"Date,Description,Amount\n03/04/2026,Shop,-5\n"
    r = im.read_statement("a.csv", raw)
    assert r["ambiguous_dates"] and r["rows"][0]["date"] == "2026-04-03"
    assert im.read_statement("a.csv", raw, order="mdy")["rows"][0]["date"] == "2026-03-04"


def test_ofx_and_qif():
    ofx = b"OFXHEADER:100\n<OFX><BANKTRANLIST><STMTTRN><DTPOSTED>20260502120000<TRNAMT>-4.50<FITID>77" \
          b"<NAME>Tea &amp; Co\n</STMTTRN></BANKTRANLIST></OFX>"
    row = im.read_statement("x.ofx", ofx)["rows"][0]
    assert (row["date"], row["amount"], row["description"], row["ref"]) == ("2026-05-02", "-4.50", "Tea & Co", "77")
    qif = b"!Type:Bank\nD05/28'26\nT-1,200.00\nPRent\n^\n"
    assert im.read_statement("x.qif", qif)["rows"][0]["date"] == "2026-05-28"


def test_import_learns_and_skips_duplicates(ledger, add):
    add("2026-01-05", "GREENFIELD MARKET 0042", 10, "Groceries")
    checking = ledger.find("Assets", "Checking")
    raw = b"Date,Description,Amount\n2026-05-01,GREENFIELD MARKET 0099,-20\n2026-05-01,GREENFIELD MARKET 0099,-20\n"
    rows = im.suggest(ledger, checking, im.read_statement("a.csv", raw)["rows"])
    assert rows[0]["category_id"] == ledger.find("Expenses", "Groceries")
    assert im.commit(ledger, checking, rows) == {"added": 2, "skipped": 0}
    again = im.suggest(ledger, checking, im.read_statement("a.csv", raw)["rows"])
    assert all(r["duplicate"] for r in again)
    assert im.commit(ledger, checking, again) == {"added": 0, "skipped": 2}


XML = """<?xml version="1.0"?>
<gnc-v2 xmlns:gnc="g" xmlns:act="a" xmlns:trn="t" xmlns:split="s" xmlns:cmdty="c" xmlns:ts="ts" xmlns:slot="sl">
<gnc:book>
{accounts}
<gnc:transaction><trn:id>t1</trn:id><trn:currency><cmdty:space>CURRENCY</cmdty:space><cmdty:id>EUR</cmdty:id>
</trn:currency><trn:date-posted><ts:date>2026-02-03 10:59:00 +0000</ts:date></trn:date-posted>
<trn:description>Buy</trn:description><trn:splits>
<trn:split><split:value>20000/100</split:value><split:quantity>4/1</split:quantity><split:account>S</split:account>
<split:reconciled-state>n</split:reconciled-state></trn:split>
<trn:split><split:value>-20000/100</split:value><split:quantity>-20000/100</split:quantity>
<split:account>B</split:account><split:reconciled-state>y</split:reconciled-state></trn:split>
</trn:splits></gnc:transaction>
<gnc:template-transactions><gnc:transaction><trn:id>tpl</trn:id></gnc:transaction></gnc:template-transactions>
</gnc:book></gnc-v2>"""


def gnucash_xml():
    def account(guid, name, kind, parent, space="CURRENCY", symbol="EUR"):
        up = f"<act:parent>{parent}</act:parent>" if parent else ""
        return (f"<gnc:account><act:name>{name}</act:name><act:id>{guid}</act:id><act:type>{kind}</act:type>"
                f"<act:commodity><cmdty:space>{space}</cmdty:space><cmdty:id>{symbol}</cmdty:id></act:commodity>"
                f"{up}</gnc:account>")
    return XML.format(accounts="".join([
        account("R", "Root", "ROOT", None), account("A", "Assets", "ASSET", "R"),
        account("B", "Bank", "BANK", "A"), account("S", "Shares", "STOCK", "A", "XETRA", "ABC")])).encode()


def test_gnucash_xml(ledger):
    result = im.import_gnucash(ledger, gzip.compress(gnucash_xml()))
    assert (result["accounts"], result["transactions"], result["skipped"], result["currency"]) == (3, 1, 0, "EUR")
    assert ledger.register(ledger.find("Assets", "Shares"))["balance"] == 4
    assert Reports(ledger, TODAY).net_worth("2026-06-01")["net"] == 0


def test_gnucash_sqlite(ledger, tmp_path):
    path = tmp_path / "b.gnucash"
    c = sqlite3.connect(path)
    c.executescript("""
    CREATE TABLE commodities (guid, namespace, mnemonic, fullname, fraction);
    CREATE TABLE accounts (guid, name, account_type, commodity_guid, parent_guid, code,
      description, hidden, placeholder);
    CREATE TABLE transactions (guid, currency_guid, num, post_date, enter_date, description);
    CREATE TABLE splits (guid, tx_guid, account_guid, memo, reconcile_state, value_num, value_denom,
      quantity_num, quantity_denom);
    CREATE TABLE prices (guid, commodity_guid, currency_guid, date, value_num, value_denom);
    INSERT INTO commodities VALUES ('u','CURRENCY','USD','Dollar',100);
    INSERT INTO accounts VALUES ('r','Root','ROOT',NULL,NULL,'','',0,0),('b','Bank','BANK','u','r','','',0,0),
      ('i','Pay','INCOME','u','r','','',0,0);
    INSERT INTO transactions VALUES ('t','u','','2026-01-02 10:59:00','','Salary');
    INSERT INTO splits VALUES ('1','t','b','','c',5000,100,5000,100),('2','t','i','','n',-5000,100,-5000,100);
    """)
    c.close()
    assert im.import_gnucash(ledger, path.read_bytes())["transactions"] == 1
    assert ledger.register(ledger.find("Bank"))["balance"] == 50


def test_gnucash_refusals(ledger, add):
    with pytest.raises(LedgerError, match="look like"):
        im.import_gnucash(ledger, b"hello")
    with pytest.raises(LedgerError, match="refused"):
        im.import_gnucash(ledger, b'<!DOCTYPE x [<!ENTITY a "b">]><gnc-v2/>')
    assert ledger.find("Assets", "Checking")
    add("2026-01-05", "Shop", 1, "Groceries")
    with pytest.raises(LedgerError, match="empty"):
        im.import_gnucash(ledger, gnucash_xml())
