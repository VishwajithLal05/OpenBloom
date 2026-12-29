# Contributing

Thank you for helping. Small fixes can go straight to a pull request. For anything larger, open an issue first so nobody's work is wasted.

## Set up

```sh
git clone https://github.com/VishwajithLal05/OpenBloom.git
cd OpenBloom
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
OPENBLOOM_HOME=/tmp/bloom openbloom --demo
```

Setting `OPENBLOOM_HOME` keeps your own book out of your experiments.

## Check your change

```sh
ruff check .
pytest -m "not browser and not live"
playwright install chromium && pytest -m browser
pytest -m live                # asks Yahoo Finance; run it only if you accept its terms
```

## What we hold to

- **The books must balance.** Any change to the ledger needs a test. Amounts are whole numbers, never floats, until they are displayed.
- **Nothing leaves the computer** unless the user turned it on and the interface says so. No analytics, remote fonts or CDNs.
- **Never guess silently.** If a price is missing or a row can't be read, say so.
- **Plain words.** Write for someone who has never kept accounts. Say what happened and what to do next.
- **Usable by everyone.** Keyboard access, visible focus, and never colour alone to carry meaning.
- **Licences.** Only add code compatible with the MIT licence, and keep its notice. Don't copy from GnuCash or other GPL projects.

Never attach a real book, statement or screenshot of your own finances to an issue. Use the demo.

By contributing you agree that your work is licensed under the MIT licence.
