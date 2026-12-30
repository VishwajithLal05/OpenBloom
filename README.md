<p align="center"><img src="berg/web/icon.svg" width="72" alt=""></p>
<h1 align="center">Berg</h1>
<p align="center">Your money and the markets, on your own computer.</p>

Most of an iceberg is out of sight, and so is most of what happens to your money. Berg brings it to the surface.

It is a free, open-source app with two sides. **Money** keeps your accounts, budget and goals. **Terminal** is a keyboard-driven market workspace. They share one book, so the portfolio you study in the Terminal is the one you actually own.

![The Money overview: spending by category drawn as a flower, net worth and observations](docs/images/overview.png)

![The Terminal: price chart, trend reading, world indices and portfolio](docs/images/terminal.png)

*The screenshots show the built-in demo. Its household, companies and prices are invented.*

## Download

Get the file for your system and open it. There is nothing else to install.

| System | Download | Open it |
| --- | --- | --- |
| Windows 10 or 11 | [Berg-Windows.exe](https://github.com/VishwajithLal05/OpenBloom/releases/latest/download/Berg-Windows.exe) | Double-click it |
| Mac with an Apple chip (M1 or newer) | [Berg-Mac-Apple-Silicon.zip](https://github.com/VishwajithLal05/OpenBloom/releases/latest/download/Berg-Mac-Apple-Silicon.zip) | Double-click the zip, then Berg |
| Mac with an Intel chip | [Berg-Mac-Intel.zip](https://github.com/VishwajithLal05/OpenBloom/releases/latest/download/Berg-Mac-Intel.zip) | Double-click the zip, then Berg |
| Linux (64-bit Intel or AMD) | [Berg-Linux.tar.gz](https://github.com/VishwajithLal05/OpenBloom/releases/latest/download/Berg-Linux.tar.gz) | Unpack it and run `Berg`. It opens in your browser |

**Your computer will warn you the first time**, because the files are not signed with a paid Microsoft or Apple certificate.

- **Windows:** at "Windows protected your PC", choose **More info**, then **Run anyway**.
- **Mac:** close the message, open **System Settings > Privacy & Security**, scroll down and choose **Open Anyway**.

Not sure which Mac you have? Choose **Apple menu > About This Mac** and look for "Chip" or "Processor".

**Used it when it was called OpenBloom?** Quit OpenBloom, then open Berg. Your accounts, entries and backups come with you. [What happens to the old folder](docs/user-guide.md#coming-from-openbloom).

Choose **Look around with a demo** to try Berg before entering anything.

### Run it from the code instead

You need [Python 3.11 or newer](https://www.python.org/downloads/). [Download the code](https://github.com/VishwajithLal05/OpenBloom/archive/refs/heads/main.zip), unpack it, and open `start.bat` on Windows, `start.command` on a Mac or `start.sh` on Linux. The first start fetches what it needs and takes about a minute. If you use Python tools already, `pip install .` in that folder gives you a `berg` command.

## What it does

**Money**

- Add spending, income and transfers in one short form. Each becomes a balanced double entry.
- See an account tree with registers, split entries and matching against bank statements.
- Set a monthly plan for each category and see what is left.
- Track investments, savings goals, regular bills and net worth.
- Keep accounts in several currencies.
- Import bank files (CSV, OFX, QFX, QIF), PDF statements and whole [GnuCash](https://www.gnucash.org/) books.

**Terminal**

- Type a ticker and a function: `AAPL GP` for a chart, `AAPL FA` for its accounts, `WEI` for world indices.
- Work in up to four panels that can follow the same security.
- Read a plain-language account of a trend, with every number behind it.
- Compare securities, check how your holdings move together, and set price alerts.

The [user guide](docs/user-guide.md) covers everyday use and the [Terminal guide](docs/terminal.md) lists every function.

## Privacy

Your book is one file on your computer. There is no account, no telemetry and no cloud copy. The app answers only to the computer it runs on.

Market data is off until you turn it on. When it is on, Berg sends ticker symbols and currency pairs to Yahoo Finance, and never sends balances or transactions. [How this is enforced](docs/privacy.md).

## Know the limits

- **Market data is unofficial.** It comes from Yahoo Finance through [yfinance](https://github.com/ranaroussi/yfinance). Yahoo's terms restrict automated access, and yfinance describes the data as intended for personal use only. It can be late, wrong or unavailable. Read [Data sources](docs/data-sources.md) before relying on it.
- **It is not advice.** Berg records and explains. Decisions are yours.
- **It is version 0.1.** Keep backups; Berg makes them automatically and Settings shows where.
- **Your book is not encrypted.** Protect your computer with a password and disk encryption.

## Take part

Bug reports, ideas and code are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md). Report security problems [privately](SECURITY.md).

| Document | For |
| --- | --- |
| [User guide](docs/user-guide.md) | Everyday use |
| [Terminal guide](docs/terminal.md) | Functions and keys |
| [Importing](docs/importing.md) | Bank files and GnuCash |
| [Architecture](docs/architecture.md) | How the code fits together |
| [Data sources](docs/data-sources.md) | Yahoo, and adding others |
| [Roadmap](docs/roadmap.md) | What comes next |

## Licence

[MIT](LICENSE). Bundled components keep their own licences, listed in [docs/third-party.md](docs/third-party.md). Price charts use [TradingView Lightweight Charts™](https://www.tradingview.com/).

Berg is an independent project. It is not affiliated with or endorsed by Bloomberg, Yahoo, OpenBB, GnuCash or TradingView. Their names belong to them.
