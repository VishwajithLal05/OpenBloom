# Importing

Every import makes a backup first. Files are read on your computer and are not kept.

## Bank files

Choose the account, then the file. OpenBloom shows every row before anything is saved.

| Format | Notes |
| --- | --- |
| OFX, QFX | The most reliable, because the bank gives each entry its own number |
| CSV | Columns are recognised from their headings. Open **Columns** to correct them |
| QIF | An older format |
| PDF | For banks that offer nothing else. [Check it more carefully](#pdf-statements) |

- **Dates.** `03/04/2026` can mean 3 April or 4 March. When a file doesn't settle it, OpenBloom asks you to check.
- **Categories.** Suggestions come from how you filed similar descriptions before.
- **Doubles.** Rows imported before are unticked. Entries you typed by hand, or imported from another format, are not recognised as the same, so look out for those.

## PDF statements

A PDF is made for reading, not for importing, so choose another format if your bank has one. OpenBloom isn't built for particular banks. It looks for a table with a date and an amount on its lines, works out the columns from their headings, and shows you the result to check.

- **Tested against the balance.** If the statement prints a balance after its entries, OpenBloom tests each amount against it and says how many agree. Without one, compare the totals under the list with your statement.
- **Lines to check.** A line that doesn't fit the balance, or doesn't say whether money came in or went out, is marked **Check** and left out until you tick it.
- **Corrections.** You can change every date, description and amount, add a missing line, or swap money in and money out for the whole list.
- **Pictures.** Some banks store pages as pictures, and so do scanners. OpenBloom recognises the text in them, on your computer, which takes a few seconds a page. It reads each page twice. An amount that no balance proves, or a date that is hard to read, is marked **Check**. Descriptions are never proven, so compare them with the statement.
- **Passwords.** If the PDF has one, OpenBloom asks for it and doesn't keep it.

What it can't read:

- pictures that are blurred, handwritten or in other than Latin letters
- statements that show entries as paragraphs or cards, without a date at the start or in a date column
- dates outside the Western calendar, or month names other than English, German, French, Spanish, Italian, Portuguese and Dutch
- several accounts in one PDF as separate accounts. Untick the lines that belong elsewhere

Text recognition is part of the downloads. The Mac download needs macOS 15 for it. If you start OpenBloom from the source, it is installed where it exists: Windows and Linux on 64-bit Intel or AMD, Linux on ARM, and macOS 15 or newer. Everything else works without it.

If OpenBloom finds no entries, it offers a report on how the PDF is built, with every letter and digit masked except in column headings. Look through it and paste it into [an issue](https://github.com/VishwajithLal05/OpenBloom/issues). If the statement is read badly instead, describe the column headings and one invented line. Never attach the statement.

## GnuCash

OpenBloom reads GnuCash books saved as XML (the default) or SQLite. The import needs an OpenBloom book with no entries, and it replaces the starter accounts. Your GnuCash file is not changed.

| Brought over | Left behind |
| --- | --- |
| Accounts and their tree | Budgets |
| Entries, splits, memos and reconciled marks | Scheduled transactions |
| Securities and currencies | Invoices, customers and other business records |
| Price history | Lots and saved reports |

Afterwards, compare a few balances with GnuCash. Entries that don't balance or can't be read are skipped, and OpenBloom says how many.
