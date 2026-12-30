"""Puts the pieces together and guards the door."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from . import __version__
from .api import market, money, system
from .api.state import State
from .carry_over import carry_over
from .ledger.money import LedgerError
from .market.base import MarketError

WEB = Path(__file__).parent / "web"
LOCAL = {"127.0.0.1", "localhost", "[::1]"}
HEADERS = {
    # Pages can load nothing from, and send nothing to, anywhere but this computer.
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline';"
    " font-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none';"
    " frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cache-Control": "no-store",
}


def _refusal(request: Request) -> str | None:
    host = request.headers.get("host", "")
    if (host if host.endswith("]") else host.rsplit(":", 1)[0]) not in LOCAL:
        return "Berg only answers to this computer."  # stops DNS rebinding
    if not request.url.path.startswith("/api/"):
        return None
    if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        return "Another website tried to reach Berg, and was refused."
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        if origin and origin != f"http://{host}":
            return "Another website tried to reach Berg, and was refused."
        if request.headers.get("x-berg") != "1":  # other sites can't set this without permission
            return "The request did not come from Berg."
    return None


def create_app() -> FastAPI:
    app = FastAPI(title="Berg", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    carry_over()
    app.state.berg = State()
    app.state.quit = None  # set when a browser shows the app, because closing a tab stops nothing

    @app.middleware("http")
    async def guard(request: Request, call_next):
        reason = _refusal(request)
        response = JSONResponse({"error": reason}, 403) if reason else await call_next(request)
        for name, value in HEADERS.items():
            response.headers[name] = value
        return response

    @app.exception_handler(LedgerError)
    async def ledger_error(_: Request, error: LedgerError) -> JSONResponse:
        return JSONResponse({"error": str(error)}, 422)

    @app.exception_handler(ValueError)
    async def value_error(_: Request, error: ValueError) -> JSONResponse:
        return JSONResponse({"error": str(error)}, 422)

    @app.exception_handler(MarketError)
    async def market_error(_: Request, error: MarketError) -> JSONResponse:
        codes = {"off": 409, "not_found": 404, "rate_limited": 429, "unsupported": 422}
        return JSONResponse({"error": str(error), "kind": error.kind}, codes.get(error.kind, 502))

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, error: HTTPException) -> JSONResponse:
        return JSONResponse({"error": str(error.detail)}, error.status_code)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        first = error.errors()[0]
        field = str(first["loc"][-1]).replace("_", " ")
        return JSONResponse({"error": f"Check “{field}”: {first['msg'].lower()}."}, 422)

    for part in (system, money, market):
        app.include_router(part.router)

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(WEB / "index.html")

    app.mount("/", StaticFiles(directory=WEB), name="web")
    return app
