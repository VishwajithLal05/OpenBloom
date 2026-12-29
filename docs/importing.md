# Importing

Every import makes a backup first. Files are read on your computer and are not kept.

## Bank files

Choose the account, then the file. OpenBloom shows every row before anything is saved.

| Format | Notes |
| --- | --- |
| OFX, QFX | The most reliable, because the bank gives each entry its own number |
| CSV | Columns are recognised from their headings. Open **Columns** to correct them |
| QIF | An older format |

- **Dates.** `03/04/2026` can mean 3 April or 4 March. When a file doesn't settle it, OpenBloom asks you to check.
- **Categories.** Suggestions come from how you filed similar descriptions before.
- **Doubles.** Rows imported before are unticked. Entries you typed by hand are not recognised as the same, so look out for those.

## GnuCash

OpenBloom reads GnuCash books saved as XML (the default) or SQLite. The import needs an OpenBloom book with no entries, and it replaces the starter accounts. Your GnuCash file is not changed.

| Brought over | Left behind |
| --- | --- |
| Accounts and their tree | Budgets |
| Entries, splits, memos and reconciled marks | Scheduled transactions |
| Securities and currencies | Invoices, customers and other business records |
| Price history | Lots and saved reports |

Afterwards, compare a few balances with GnuCash. Entries that don't balance or can't be read are skipped, and OpenBloom says how many.
