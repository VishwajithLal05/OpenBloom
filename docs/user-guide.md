# User guide

## First run

Choose the currency you use most. Berg creates a starter set of accounts that you can rename, add to or hide. Then copy in today's balances from your bank app.

Your main currency can't be changed later in version 0.1, so choose it with care. You can still add accounts in other currencies.

## Adding money in or out

Press **Add**, then pick **Spent**, **Received** or **Moved**.

- **Spent**: money left an account for a category, such as Groceries.
- **Received**: money arrived, such as a salary.
- **Moved**: money went between your own accounts. Paying a credit card bill is a move, not spending, because the purchases were already counted.

**Split across categories** divides one payment. A supermarket trip can be part Groceries and part Shopping.

## Why every entry has two sides

Money always comes from somewhere and goes somewhere. Berg records both, which is called double entry. It means the totals can be checked: if the two sides of an entry differ, it can't be saved.

## Accounts

The tree on the left groups accounts into assets, liabilities, income, expenses and equity. Select one to see its entries and the balance after each. Select an entry to edit or delete it.

**Match to a statement** compares an account with your bank statement. Enter the statement's balance, tick each entry that appears on it, and finish when the two agree. If they never agree, an entry is missing, doubled or has the wrong amount.

## Budget

Type a plan next to a category. It applies to that month and every later month until you change it. Changing it also replaces any later plans you had set for that category. **Fill empty plans with my usual spending** uses your average of the last three months.

On the overview, each petal of the flower is a category. A petal that reaches the ring has used its whole plan, and one that turns pink has gone past it. The dotted circle shows how much of the month has passed. Without a plan, the ring is your three-month average.

## Investments

**Record a trade** for something you bought or sold, or for a dividend. The account you pay from must use the currency the investment trades in.

**Update prices** fetches the last two years of prices for what you hold. Gains use average cost, which may differ from the method your tax office requires.

If a company split its shares while you held it, add an entry on that investment account with an amount of 0 and the number of extra shares.

## Goals

A goal watches the balance of one account and works out how much to add each month to reach the target in time.

## Backups

Berg makes a backup each time it starts and before every import, and keeps the latest 20. **Settings** shows the folder and can restore any of them. Copy one somewhere else from time to time.

## Where the book is kept

| System | Folder |
| --- | --- |
| Windows | `%APPDATA%\Berg` |
| macOS | `~/Library/Application Support/Berg` |
| Linux | `~/.local/share/berg` |

To keep it elsewhere, set the environment variable `BERG_HOME` to a folder. Avoid folders that sync while Berg is running, because a half-synced file can be damaged.

## Coming from OpenBloom

Berg was called OpenBloom up to version 0.1.2. Quit OpenBloom before you open Berg for the first time. Berg then copies your book and its backups into its own folder. An `OPENBLOOM_HOME` variable still works.

The old folder is left as it was, as a spare copy. Entries you add in OpenBloom after that don't reach Berg, so use only Berg from then on. Once everything looks right, you can delete the old app and the old folder: `%APPDATA%\OpenBloom` on Windows, `~/Library/Application Support/OpenBloom` on macOS, `~/.local/share/openbloom` on Linux. If you set `OPENBLOOM_HOME`, both apps share that folder, so delete only `openbloom.db` and the backups that start with `openbloom-`.

## Leaving

**Settings** exports all entries as CSV and the whole book as JSON. The book itself is a standard SQLite file.
