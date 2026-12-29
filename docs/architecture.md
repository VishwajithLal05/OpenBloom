# Architecture

OpenBloom is a small web server that runs on the user's computer and serves its own pages.

```mermaid
flowchart LR
  Pages["Web pages<br>openbloom/web"] -->|local requests| API["Local service<br>server.py, api/"]
  API --> Ledger["Ledger<br>ledger/"]
  API --> Market["Market data<br>market/"]
  Ledger --> Book[("Book<br>openbloom.db")]
  Market -->|symbols only, if turned on| Yahoo["Yahoo Finance"]
```

| Part | Holds |
| --- | --- |
| `openbloom/db.py` | Schema, migrations, backups |
| `openbloom/ledger/money.py` | Exact conversion between typed amounts and stored whole numbers |
| `openbloom/ledger/service.py` | Accounts and transactions. Interactive writes go through here |
| `openbloom/ledger/reports.py` | Net worth, budgets, holdings, insights |
| `openbloom/ledger/importers.py` | Bank files and GnuCash |
| `openbloom/ledger/pdf.py` | PDF statements: letters to lines, columns from the heading, amounts tested against the balance |
| `openbloom/ledger/ocr.py` | Text recognition for PDF pages that are pictures, with Tesseract and the model in `ocr-data` |
| `openbloom/market/base.py` | What a data source must provide |
| `openbloom/market/service.py` | Caching and side-by-side lookups |
| `openbloom/market/analytics.py` | Indicators and the trend reading |
| `openbloom/api/` | Routes |
| `openbloom/web/` | Pages, styles, fonts, charts |

## Decisions

**Whole numbers for money.** Every amount is an integer in the smallest unit of its currency or security. Decimals appear only at the edges.

**Two amounts per split.** `value` is in the transaction's currency and must add up to zero across the transaction. `quantity` is in the account's own unit, such as euros or shares. This is how one entry can move dollars into shares.

**Valuation uses the latest known price.** Prices come from entries, from GnuCash or from the market source. A holding with no price counts as zero and the page says so.

**No build step for the pages.** They use Preact with tagged templates, loaded as plain modules. Edit a file and reload.

**The demo is a separate file.** Starting it can't touch the real book. Its market is generated and its companies are invented.

## Changing the schema

Add an entry to `MIGRATIONS` in `db.py`. Never edit one that has been released, because it has already run on people's books.

## The door

`server.py` refuses requests whose host is not this computer, requests started by other sites, and changes that lack OpenBloom's own header. A content security policy stops the pages from loading or sending anything elsewhere. See [Privacy](privacy.md).
