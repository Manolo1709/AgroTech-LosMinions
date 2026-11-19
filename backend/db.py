# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Conexión a la base de datos y creación de tablas."""

from collections.abc import Iterator

from sqlalchemy import event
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


def init_db(eng=None) -> None:
    SQLModel.metadata.create_all(eng or engine)


def get_session() -> Iterator[Session]:
    """Dependencia de FastAPI: una sesión por petición."""
    with Session(engine) as session:
        yield session
