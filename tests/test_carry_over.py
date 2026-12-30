"""People who used the app as OpenBloom must find everything in Berg."""

import sys

import pytest

from berg import config, db
from berg.carry_over import carry_over
from berg.ledger.service import Ledger


def make_old(folder):
    (folder / "backups").mkdir(parents=True)
    conn = db.connect(folder / "openbloom.db")
    db.migrate(conn)
    book = Ledger(conn)
    book.setup("AED")
    book.save_transaction({"date": "2026-01-05", "description": "Before the rename", "splits": [
        {"account_id": book.find("Expenses", "Groceries"), "value": 12},
        {"account_id": book.find("Assets", "Checking"), "value": -12}]})
    copy = db.connect(folder / "backups" / "openbloom-20260105-100000-000001.db")
    conn.backup(copy)
    copy.close()
    conn.close()


def entries():
    conn = db.connect(config.book_path())
    try:
        return [r["description"] for r in conn.execute("SELECT description FROM transactions")]
    finally:
        conn.close()


@pytest.fixture
def usual(tmp_path, monkeypatch):
    """The folders a person has who never set a variable."""
    monkeypatch.delenv("BERG_HOME")
    monkeypatch.delenv("OPENBLOOM_HOME", raising=False)
    for name in ("HOME", "USERPROFILE", "APPDATA", "XDG_DATA_HOME"):
        monkeypatch.setenv(name, str(tmp_path))
    return config.old_dir()


def test_usual_folder(usual):
    make_old(usual)
    (usual / "window").mkdir()
    (usual / "window" / "layout").write_text("x")
    before = (usual / "openbloom.db").read_bytes()
    assert carry_over()
    assert config.data_dir() != usual and entries() == ["Before the rename"]
    assert [f.name for f in config.backup_dir().iterdir()] == ["berg-20260105-100000-000001.db"]
    assert (config.data_dir() / "window" / "layout").exists()
    assert (usual / "openbloom.db").read_bytes() == before
    if sys.platform != "win32":
        assert config.book_path().stat().st_mode & 0o077 == 0


def test_only_once(usual):
    make_old(usual)
    assert carry_over()
    conn = db.connect(config.book_path())
    conn.execute("UPDATE transactions SET description = 'Changed in Berg'")
    conn.close()
    assert not carry_over() and entries() == ["Changed in Berg"]


def test_interrupted_copy_starts_again(usual):
    make_old(usual)
    (config.data_dir() / "carry-over.tmp").write_bytes(b"half a book")
    assert carry_over() and entries() == ["Before the rename"]


def test_nothing_to_bring(usual):
    assert not carry_over() and not config.book_path().exists()


def test_old_variable_still_counts(tmp_path, monkeypatch):
    monkeypatch.delenv("BERG_HOME")
    monkeypatch.setenv("OPENBLOOM_HOME", str(tmp_path / "mine"))
    make_old(tmp_path / "mine")
    from berg.server import create_app
    create_app()
    assert config.data_dir() == tmp_path / "mine" and entries() == ["Before the rename"]
