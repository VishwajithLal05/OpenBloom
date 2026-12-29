"""First run, settings, backups and exports."""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .. import __version__, config, db
from ..ledger import exporters
from .state import Conn, Json, LedgerDep, StateDep, today

router = APIRouter(prefix="/api")


@router.get("/status")
def status(request: Request, state: StateDep, conn: Conn, ledger: LedgerDep) -> Json:
    return {
        "version": __version__, "demo": state.demo, "today": today(),
        "ready": bool(conn.execute("SELECT 1 FROM accounts LIMIT 1").fetchone()),
        "currency": ledger.base, "market": state.market.status, "folder": str(config.data_dir()),
        "gain_colors": db.get_setting(conn, "gain_colors", "green-red"),
        "can_quit": request.app.state.quit is not None,
    }


@router.post("/quit")
def quit_app(request: Request) -> Json:
    if request.app.state.quit is None:
        raise HTTPException(409, "Close the window to quit OpenBloom.")
    request.app.state.quit()
    return {"ok": True}


class Setup(BaseModel):
    currency: str
    market: bool = False


@router.post("/setup")
def setup(body: Setup, state: StateDep, ledger: LedgerDep) -> Json:
    ledger.setup(body.currency)
    if body.market and not state.demo:
        db.set_setting(ledger.conn, "market_source", "yahoo")
        state.market.use("yahoo")
    return {"ok": True}


class Settings(BaseModel):
    market_source: Literal["off", "yahoo"] | None = None
    gain_colors: Literal["green-red", "blue-orange"] | None = None


@router.post("/settings")
def settings(body: Settings, state: StateDep, conn: Conn) -> Json:
    for key, value in body.model_dump(exclude_none=True).items():
        if key == "market_source":
            if state.demo:
                raise HTTPException(409, "The demo always uses its own invented market.")
            state.market.use(value)
        db.set_setting(conn, key, value)
    return {"ok": True}


class Demo(BaseModel):
    on: bool


@router.post("/demo")
def demo(body: Demo, state: StateDep) -> Json:
    state.set_demo(body.on)
    return {"demo": state.demo}


@router.get("/export/transactions.csv")
def export_csv(ledger: LedgerDep) -> Response:
    return Response("\ufeff" + exporters.to_csv(ledger), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="openbloom-{today()}.csv"'})


@router.get("/export/book.json")
def export_json(conn: Conn) -> JSONResponse:
    return JSONResponse(exporters.to_json(conn), headers={
        "Content-Disposition": f'attachment; filename="openbloom-{today()}.json"'})


@router.get("/backups")
def backups() -> Json:
    files = sorted(config.backup_dir().glob("openbloom-*.db"), reverse=True)
    return {"folder": str(config.backup_dir()),
            "files": [{"name": f.name, "size": f.stat().st_size, "time": int(f.stat().st_mtime)} for f in files]}


@router.post("/backups")
def make_backup(state: StateDep, conn: Conn) -> Json:
    if state.demo:
        raise HTTPException(409, "Leave the demo to back up your own book.")
    return {"name": db.backup(conn, config.backup_dir()).name}


class Restore(BaseModel):
    name: str


@router.post("/backups/restore")
def restore(body: Restore, state: StateDep) -> Json:
    if state.demo:
        raise HTTPException(409, "Leave the demo before restoring a backup.")
    if not re.fullmatch(r"openbloom-[\d-]+\.db", body.name):
        raise HTTPException(400, "That is not a backup.")
    path = config.backup_dir() / body.name
    if not path.is_file():
        raise HTTPException(404, "That backup no longer exists.")
    state.restore(path)
    return {"ok": True}


@router.post("/backups/upload")
async def restore_upload(file: UploadFile, state: StateDep) -> Json:
    if state.demo:
        raise HTTPException(409, "Leave the demo before restoring a backup.")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "upload.db"
        path.write_bytes(await file.read())
        state.restore(path)
    return {"ok": True}
