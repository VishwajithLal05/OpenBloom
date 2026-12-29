# Privacy

**What is stored.** One SQLite file, its backups, and a small cache that yfinance keeps when market data is on. [Where to find the book](user-guide.md#where-the-book-is-kept).

**What leaves the computer.** Nothing, until you turn on market data. Then these are sent to Yahoo Finance:

- ticker symbols you look at, watch, hold or set alerts for
- pairs between your currencies
- the words you type when searching for a ticker

Yahoo also sees your internet address, as any website does. A list of tickers can hint at what you own, though not how much. Balances, transactions and account names are never sent.

Opening a news story takes you to that website in your browser.

**How it is enforced.**

- The service listens on `127.0.0.1` only.
- A content security policy blocks the pages from contacting anything else. The browser tests fail if a page asks for something outside the computer.
- Other websites open in your browser can't read or change your book.

**What it does not protect against.** The book is not encrypted. Other programs running under your user account can read it. While OpenBloom is running, other people logged in to the same computer could reach it too, so close it on a shared machine.
