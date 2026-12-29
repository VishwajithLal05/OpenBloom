# Bundled and required components

Shipped inside OpenBloom:

| Component | Licence |
| --- | --- |
| [TradingView Lightweight Charts](https://github.com/tradingview/lightweight-charts) 5.4.0 | Apache-2.0 |
| [Preact](https://github.com/preactjs/preact) with [htm](https://github.com/developit/htm) 3.1.1 | MIT, Apache-2.0 |
| [Bricolage Grotesque](https://github.com/ateliertriay/bricolage) | OFL-1.1 |
| [IBM Plex Sans](https://github.com/IBM/plex) | OFL-1.1 |
| [Tesseract's English model](https://github.com/tesseract-ocr/tessdata_fast) (tessdata_fast) | Apache-2.0 |

Installed alongside it: [FastAPI](https://github.com/fastapi/fastapi) (MIT), [Uvicorn](https://github.com/encode/uvicorn) (BSD-3-Clause), [python-multipart](https://github.com/Kludex/python-multipart) (Apache-2.0), [yfinance](https://github.com/ranaroussi/yfinance) (Apache-2.0), [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) (BSD-3-Clause and Apache-2.0, with the PDFium library) and what they depend on. Optional: [pywebview](https://github.com/r0x0r/pywebview) (BSD-3-Clause), [tesserocr](https://github.com/sirfz/tesserocr) (MIT, with the [Tesseract](https://github.com/tesseract-ocr/tesseract) library under Apache-2.0).

tesserocr for Linux comes with libjbig, which is under the GPL and which OpenBloom doesn't use. The Linux download leaves it out and puts an empty stand-in in its place (`packaging/no_jbig.c`).

OpenBloom follows GnuCash's double-entry method and reads its files. It contains no GnuCash code, which is under the GPL. Please keep it that way: don't copy GPL code into this repository.

Lightweight Charts must keep its credit. Don't remove the logo in the charts or the line in Settings.
