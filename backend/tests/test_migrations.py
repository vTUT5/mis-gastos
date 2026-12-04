"""Migración del esquema viejo -> ETAPA 2, solo con BDs temporales."""
import sqlite3

from sqlalchemy import create_engine, inspect, text

from app.migrations import run_migrations

OLD_SCHEMA = """
CREATE TABLE transactions (
    id INTEGER NOT NULL,
    date DATE NOT NULL,
    description_raw VARCHAR(500) NOT NULL,
    merchant VARCHAR(500) NOT NULL,
    amount BIGINT NOT NULL,
    kind VARCHAR(10) NOT NULL,
    category VARCHAR(100) NOT NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id)
);
CREATE INDEX ix_transactions_category ON transactions (category);
CREATE INDEX ix_transactions_dedupe ON transactions (date, description_raw, amount, kind);
"""


def make_old_db(path, rows=5):
    con = sqlite3.connect(path)
    con.executescript(OLD_SCHEMA)
    for i in range(rows):
        con.execute(
            "INSERT INTO transactions (date, description_raw, merchant, amount, kind, category, created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (f"2026-09-{i + 1:02d}", f"COMPRA {i}", f"COMERCIO {i}", 1000 * (i + 1), "expense",
             "Sin categoría", "2026-09-30 00:00:00"),
        )
    con.commit()
    con.close()


def dump(path):
    con = sqlite3.connect(path)
    try:
        return con.execute("SELECT id, date, description_raw, merchant, amount, kind, category FROM transactions ORDER BY id").fetchall()
    finally:
        con.close()


def test_migrates_old_schema_with_backup(tmp_path):
    db = tmp_path / "gastos.db"
    make_old_db(db, rows=7)
    original = db.read_bytes()
    before = dump(db)

    engine = create_engine(f"sqlite:///{db.as_posix()}")
    actions = run_migrations(engine)
    assert actions and "respaldo" in actions[0]

    backup = tmp_path / "gastos.db.bak"
    assert backup.read_bytes() == original
    assert dump(db) == before
    insp = inspect(engine)
    assert insp.has_table("merchant_rules") and insp.has_table("budgets")
    with engine.connect() as conn:
        sources = conn.execute(text("SELECT DISTINCT category_source FROM transactions")).all()
        assert sources == [("auto",)]
        assert conn.execute(text("SELECT COUNT(*) FROM transactions")).scalar() == 7
    engine.dispose()


def test_second_run_is_noop(tmp_path):
    db = tmp_path / "gastos.db"
    make_old_db(db)
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    run_migrations(engine)
    after_first = db.read_bytes()
    assert run_migrations(engine) == []
    assert sorted(p.name for p in tmp_path.iterdir()) == ["gastos.db", "gastos.db.bak"]
    assert db.read_bytes() == after_first
    engine.dispose()


def test_existing_bak_is_never_overwritten(tmp_path):
    db = tmp_path / "gastos.db"
    make_old_db(db)
    old_bak = tmp_path / "gastos.db.bak"
    old_bak.write_bytes(b"respaldo previo")
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    run_migrations(engine)
    assert old_bak.read_bytes() == b"respaldo previo"
    extra = [p for p in tmp_path.iterdir() if p.suffix == ".bak" and p != old_bak]
    assert len(extra) == 1 and extra[0].name.startswith("gastos.db.2")
    engine.dispose()


def test_fresh_db_creates_everything_without_backup(tmp_path):
    db = tmp_path / "nueva.db"
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    run_migrations(engine)
    assert not list(tmp_path.glob("*.bak"))
    insp = inspect(engine)
    assert {"transactions", "merchant_rules", "budgets"} <= set(insp.get_table_names())
    assert "category_source" in {c["name"] for c in insp.get_columns("transactions")}
    assert run_migrations(engine) == []
    engine.dispose()
