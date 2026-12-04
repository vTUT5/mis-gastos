"""Migracion: huecos adicionales (muchas filas, unicode, .bak con timestamp, fallo a mitad)."""
import sqlite3

import pytest
from sqlalchemy import create_engine, inspect

from app.db import Base
from app.migrations import run_migrations
from tests.test_migrations import dump, make_old_db

SPECIAL = ["CAFÉ NÚÑEZ", "PIÑATA & AÑOS", "ÁRBOL ÜBER", "Compra ñandú 100%", "日本 ★ emoji 😀", "O'Brien \"x\""]


def make_big_old_db(path, rows=600):
    make_old_db(path, rows=0)
    con = sqlite3.connect(path)
    for i in range(rows):
        text_ = SPECIAL[i % len(SPECIAL)] + f" {i}"
        con.execute(
            "INSERT INTO transactions (date, description_raw, merchant, amount, kind, category, created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (f"2026-{(i % 12) + 1:02d}-{(i % 28) + 1:02d}", "COMPRA " + text_, text_, 100 + i,
             "expense" if i % 5 else "income", "Educación" if i % 2 else "Sin categoría",
             "2026-09-30 00:00:00"),
        )
    con.commit()
    con.close()


def test_hundreds_of_rows_with_special_characters_intact(tmp_path):
    db = tmp_path / "gastos.db"
    make_big_old_db(db, rows=600)
    before = dump(db)
    original = db.read_bytes()
    assert len(before) == 600
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    run_migrations(engine)
    after = dump(db)
    assert after == before
    assert any("Ñ" in r[3] or "ñ" in r[3] for r in after) and any("É" in r[3] for r in after)
    assert any("😀" in r[3] for r in after)
    assert (tmp_path / "gastos.db.bak").read_bytes() == original
    # el .bak es una BD legible con los mismos datos
    assert dump(tmp_path / "gastos.db.bak") == before
    con = sqlite3.connect(db)
    assert con.execute("SELECT COUNT(*) FROM transactions WHERE category_source='auto'").fetchone() == (600,)
    con.close()
    engine.dispose()


def test_timestamped_backup_when_bak_exists_and_third_run(tmp_path):
    db = tmp_path / "gastos.db"
    make_old_db(db, rows=3)
    original = db.read_bytes()
    (tmp_path / "gastos.db.bak").write_bytes(b"previo")
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    actions = run_migrations(engine)
    assert "respaldo creado: gastos.db." in actions[0] and actions[0].endswith(".bak")
    stamped = [p for p in tmp_path.glob("gastos.db.*.bak")]
    assert len(stamped) == 1
    import re
    assert re.fullmatch(r"gastos\.db\.\d{8}-\d{6}(-\d+)?\.bak", stamped[0].name)
    assert stamped[0].read_bytes() == original
    assert (tmp_path / "gastos.db.bak").read_bytes() == b"previo"
    engine.dispose()


def test_two_stamped_backups_same_second_do_not_collide(tmp_path, monkeypatch):
    from app import migrations

    class FixedDT:
        @staticmethod
        def now():
            import datetime as d
            return d.datetime(2026, 1, 2, 3, 4, 5)

    monkeypatch.setattr(migrations, "datetime", FixedDT)
    db = tmp_path / "g.db"
    db.write_bytes(b"x")
    (tmp_path / "g.db.bak").write_bytes(b"1")
    first = migrations._backup_path(db)
    assert first.name == "g.db.20260102-030405.bak"
    first.write_bytes(b"2")
    second = migrations._backup_path(db)
    assert second.name == "g.db.20260102-030405-1.bak" and second != first


def test_new_db_without_transactions_table_makes_no_backup_even_if_file_exists(tmp_path):
    db = tmp_path / "vacia.db"
    sqlite3.connect(db).close()  # archivo vacio preexistente
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    run_migrations(engine)
    assert not list(tmp_path.glob("*.bak"))
    engine.dispose()


def test_in_memory_sqlite_no_backup_no_crash():
    engine = create_engine("sqlite://")
    assert run_migrations(engine)  # crea todo
    assert {"transactions", "merchant_rules", "budgets"} <= set(inspect(engine).get_table_names())
    engine.dispose()


def test_current_schema_db_is_noop_without_backup(tmp_path):
    db = tmp_path / "ok.db"
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    Base.metadata.create_all(engine)
    assert run_migrations(engine) == []
    assert not list(tmp_path.glob("*.bak"))
    engine.dispose()


def test_failure_midway_keeps_backup_and_data_recoverable(tmp_path, monkeypatch):
    db = tmp_path / "gastos.db"
    make_big_old_db(db, rows=50)
    original = db.read_bytes()
    before = dump(db)

    def boom(*args, **kwargs):
        raise RuntimeError("fallo simulado")

    engine = create_engine(f"sqlite:///{db.as_posix()}")
    monkeypatch.setattr(Base.metadata, "create_all", boom)
    with pytest.raises(RuntimeError):
        run_migrations(engine)
    monkeypatch.undo()

    # el respaldo existe y es identico al original
    assert (tmp_path / "gastos.db.bak").read_bytes() == original
    # los datos originales siguen intactos
    assert dump(db) == before
    # reintentar sin fallo completa la migracion y no pierde datos
    engine.dispose()
    engine = create_engine(f"sqlite:///{db.as_posix()}")
    run_migrations(engine)
    assert dump(db) == before
    assert {"merchant_rules", "budgets"} <= set(inspect(engine).get_table_names())
    engine.dispose()


def test_failure_midway_rolls_back_schema_changes(tmp_path, monkeypatch):
    """Estricto: si falla la migracion, el esquema no debe quedar a medias (sin columna nueva)."""
    db = tmp_path / "gastos.db"
    make_big_old_db(db, rows=20)

    def boom(*args, **kwargs):
        raise RuntimeError("fallo simulado")

    engine = create_engine(f"sqlite:///{db.as_posix()}")
    monkeypatch.setattr(Base.metadata, "create_all", boom)
    with pytest.raises(RuntimeError):
        run_migrations(engine)
    monkeypatch.undo()
    cols = {c["name"] for c in inspect(engine).get_columns("transactions")}
    assert "category_source" not in cols, "la columna nueva quedo aplicada: BD a medias (sin rollback)"
    engine.dispose()
