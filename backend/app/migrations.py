"""Migración segura del esquema (ETAPA 2).

Esquema viejo: `transactions` sin `category_source` y sin `merchant_rules` / `budgets`.

- SQLite con archivo existente al que le falta algo: ANTES de tocar nada se copia el
  archivo a `<nombre>.bak` (o `<nombre>.<YYYYmmdd-HHMMSS>.bak` si ya existe; nunca se
  sobrescribe). Luego se agrega la columna y se crean las tablas nuevas.
- Es idempotente: con el esquema al día no hace nada ni crea otro .bak.
- Otros motores (PostgreSQL): create_all + `ADD COLUMN IF NOT EXISTS`.
  En producción esto se resolvería con Alembic (migraciones versionadas); este módulo
  es un puente liviano para un proyecto personal.

Atomicidad: pysqlite no envuelve el DDL en una transacción por sí solo, así que en
SQLite se desactiva su manejo implícito (isolation_level=None) y se emite un
BEGIN IMMEDIATE ... COMMIT explícito: el ALTER y la creación de tablas se aplican juntos
o no se aplican (ROLLBACK ante cualquier error). El .bak se crea igualmente antes.
"""
import logging
import shutil
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection, Engine

from .db import Base

logger = logging.getLogger(__name__)

ADD_CATEGORY_SOURCE_SQLITE = (
    "ALTER TABLE transactions ADD COLUMN category_source VARCHAR(10) NOT NULL DEFAULT 'auto'"
)
ADD_CATEGORY_SOURCE_GENERIC = (
    "ALTER TABLE transactions ADD COLUMN IF NOT EXISTS "
    "category_source VARCHAR(10) NOT NULL DEFAULT 'auto'"
)


def _sqlite_file(engine: Engine) -> Path | None:
    """Ruta del archivo SQLite, o None si es en memoria."""
    database = engine.url.database
    if not database or database == ":memory:":
        return None
    return Path(database)


def _backup_path(db_file: Path) -> Path:
    candidate = db_file.with_name(db_file.name + ".bak")
    if not candidate.exists():
        return candidate
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    candidate = db_file.with_name(f"{db_file.name}.{stamp}.bak")
    counter = 1
    while candidate.exists():  # dos migraciones en el mismo segundo
        candidate = db_file.with_name(f"{db_file.name}.{stamp}-{counter}.bak")
        counter += 1
    return candidate


@contextmanager
def _migration_transaction(engine: Engine):
    """Conexión dentro de UNA transacción real (también para DDL en SQLite)."""
    if engine.dialect.name != "sqlite":
        with engine.begin() as conn:  # PostgreSQL ya tiene DDL transaccional
            yield conn
        return

    conn: Connection = engine.connect()
    raw = conn.connection.driver_connection
    previous_isolation = raw.isolation_level
    raw.isolation_level = None  # pysqlite no inserta BEGIN/COMMIT: los emitimos nosotros
    try:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        try:
            yield conn
            conn.exec_driver_sql("COMMIT")
        except BaseException:
            conn.exec_driver_sql("ROLLBACK")
            raise
    finally:
        raw.isolation_level = previous_isolation
        conn.close()


def run_migrations(engine: Engine) -> list[str]:
    """Deja el esquema al día. Devuelve la lista de acciones realizadas (vacía si no hubo)."""
    from . import models  # noqa: F401  (registra las tablas en Base)

    metadata = Base.metadata
    is_sqlite = engine.dialect.name == "sqlite"
    db_file = _sqlite_file(engine) if is_sqlite else None

    # Debe consultarse ANTES de conectar: sqlite crea el archivo al abrir la conexión.
    existed_before = db_file is not None and db_file.exists()

    with engine.connect() as conn:
        inspector = inspect(conn)
        has_transactions = inspector.has_table("transactions")
        missing_tables = [name for name in metadata.tables if not inspector.has_table(name)]
        missing_column = has_transactions and "category_source" not in {
            col["name"] for col in inspector.get_columns("transactions")
        }

    if not missing_tables and not missing_column:
        return []

    actions: list[str] = []
    legacy_data = has_transactions  # hay datos de un esquema anterior que proteger
    if is_sqlite and db_file is not None and existed_before and legacy_data:
        backup = _backup_path(db_file)
        shutil.copyfile(db_file, backup)
        actions.append(f"respaldo creado: {backup.name}")

    with _migration_transaction(engine) as conn:
        if missing_column:
            conn.execute(text(ADD_CATEGORY_SOURCE_SQLITE if is_sqlite else ADD_CATEGORY_SOURCE_GENERIC))
            actions.append("columna transactions.category_source agregada (valor 'auto')")
        if missing_tables:
            metadata.create_all(conn)
            actions.append(f"tablas creadas: {', '.join(missing_tables)}")

    for action in actions:
        logger.info("Migración: %s", action)
    return actions
