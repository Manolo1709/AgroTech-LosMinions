# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Conexión a la base de datos y creación de tablas."""

from collections.abc import Iterator

from sqlalchemy import event, inspect, text
from sqlmodel import Session, SQLModel, create_engine

from backend import config
from backend import models  # noqa: F401  (registra las tablas)


def make_engine(url: str):
    kwargs = {}
    if url.startswith("sqlite"):
        # Necesario porque FastAPI usa varios hilos.
        kwargs["connect_args"] = {"check_same_thread": False}
    eng = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        # SQLite no comprueba claves foráneas si no se le pide.
        @event.listens_for(eng, "connect")
        def _fk_on(dbapi_conn, _):
            dbapi_conn.execute("PRAGMA foreign_keys=ON")

    return eng


engine = make_engine(config.DATABASE_URL)


def _literal(valor):
    """Valor por defecto como literal SQL (texto, número o booleano), o None si no es sencillo."""
    if isinstance(valor, bool):
        return "1" if valor else "0"
    if isinstance(valor, (int, float)):
        return repr(valor)
    if isinstance(valor, str):
        return "'" + valor.replace("'", "''") + "'"
    return None


def _add_missing_columns(eng) -> None:
    """Añade a una base de datos antigua las columnas nuevas de los modelos.

    `create_all` crea tablas que faltan pero no cambia las que ya existen, así
    que sin esto una base de datos de una versión anterior fallaría al arrancar.
    Añade columnas opcionales y obligatorias con valor por defecto (nunca borra ni cambia datos).
    """
    insp = inspect(eng)
    for tabla in SQLModel.metadata.sorted_tables:
        if not insp.has_table(tabla.name):
            continue
        existentes = {c["name"] for c in insp.get_columns(tabla.name)}
        for col in tabla.columns:
            if col.name in existentes or col.primary_key:
                continue
            tipo = col.type.compile(dialect=eng.dialect)
            sql = f'ALTER TABLE "{tabla.name}" ADD COLUMN "{col.name}" {tipo}'
            if tabla.name == "parcels" and col.name == "holding_id":
                sql += ' REFERENCES "holdings" ("id")'
            elif not col.nullable:
                # Obligatoria: solo se puede añadir si tiene un valor por defecto sencillo.
                defecto = _literal(col.default.arg) if col.default is not None else None
                if defecto is None:
                    continue
                sql += f" NOT NULL DEFAULT {defecto}"
            with eng.begin() as conn:
                conn.execute(text(sql))


def _add_missing_indexes(eng) -> None:
    """Crea los índices que falten en bases antiguas (create_all no toca las tablas que ya existen)."""
    for tabla in SQLModel.metadata.sorted_tables:
        for indice in tabla.indexes:
            indice.create(eng, checkfirst=True)


def init_db(eng=None) -> None:
    eng = eng or engine
    SQLModel.metadata.create_all(eng)
    _add_missing_columns(eng)
    _add_missing_indexes(eng)
    from backend.limits import migrate
    from backend.organization import migrate_legacy_access
    with Session(eng) as session:
        migrate_legacy_access(session)
        migrate(session)
    if eng.dialect.name == "sqlite":
        _require_holding_on_legacy_sqlite(eng)


def _require_holding_on_legacy_sqlite(eng) -> None:
    # SQLite permite añadir la FK nullable. Las tablas nuevas ya tienen NOT NULL.
    column = next(c for c in inspect(eng).get_columns("parcels") if c["name"] == "holding_id")
    if column["nullable"]:
        with eng.begin() as conn:
            for name, operation in (("insert", "INSERT"), ("update", "UPDATE OF holding_id")):
                conn.execute(text(f"""
                    CREATE TRIGGER IF NOT EXISTS require_parcel_holding_{name}
                    BEFORE {operation} ON parcels WHEN NEW.holding_id IS NULL
                    BEGIN
                        SELECT RAISE(ABORT, 'La parcela necesita una explotación');
                    END
                """))


def get_session() -> Iterator[Session]:
    """Dependencia de FastAPI: una sesión por petición."""
    with Session(engine) as session:
        yield session
