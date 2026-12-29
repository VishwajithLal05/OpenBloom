# Terminal guide

Type a ticker, then a function, and press Enter: `AAPL DES`.

- A ticker alone keeps the panel's current function.
- A function alone keeps the panel's current ticker.
- Several tickers together open a comparison: `AAPL MSFT NVDA`.
- Put `$` before a ticker that shares its name with a function: `$W GP`.

Tickers follow Yahoo Finance: `VOD.L` for London, `RELIANCE.NS` for India's NSE, `BTC-USD` for Bitcoin, `EURUSD=X` for a currency pair and `^GSPC` for an index.

## Functions

| Type | Shows |
| --- | --- |
| `GP` | Price chart with averages, bands, RSI, MACD and volume |
| `TREND` | What the price history says, in plain words |
| `DES` | Description, latest price and key figures |
| `FA` | Income statement, balance sheet and cash flow |
| `CN` | News |
| `ANR` | Analyst ratings and price targets |
| `OMON` | Options by expiry |
| `DVD` | Dividends |
| `HDS` | Largest institutional holders |
| `HP` | Daily prices as a table |
| `COMP` | Returns of up to six securities, side by side |
| `CORR` | How closely up to six securities move together |
| `WEI` | World indices |
| `SECT` | Sectors |
| `MOST` | Largest gains, losses and volume |
| `FXC` | Currency cross rates |
| `CMDTY` | Commodities |
| `CRYP` | Crypto |
| `RATE` | US Treasury yields |
| `W` | Watchlist |
| `ALRT` | Price alerts, checked each minute while OpenBloom is open |
| `PORT` | Your own holdings and net worth |
| `HELP` | This list |

## Keys

| Key | Does |
| --- | --- |
| `/` or `Ctrl K` (`⌘ K`) | Go to the command line |
| `Alt 1` to `Alt 4` | Choose a panel |
| `Tab` | Complete a suggestion |
| `↑` `↓` | Move through suggestions |
| `Esc` | Leave the command line |

**Linked** panels follow the same security. Select **Linked** on a panel to let it keep its own.

## How the trend reading works

Up to four tests are applied to daily closing prices:

1. Is the price above its 50-day average?
2. Is the 50-day average above the 200-day average?
3. Is the 200-day average higher than it was 20 trading days ago?
4. Is the price higher than it was 126 trading days (about six months) ago?

When all pass, the label is **Upward trend**. When none pass, it is **Downward trend**. Anything between is **No clear trend**. A security needs enough history for at least three tests to get a label. The tests describe the past and predict nothing.

RSI uses Wilder's method over 14 days. MACD uses 12, 26 and 9 days. Bands are 20 days and two standard deviations. Volatility is the standard deviation of daily returns, scaled to a year of 252 trading days.
