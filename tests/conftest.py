# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from backend import config, db, limite
from backend.api import create_api
from backend.seed import seed


@pytest.fixture(autouse=True)
def limite_limpio():
    # El contador de intentos fallidos vive en memoria: cada test empieza de cero.
    limite._fallos.clear()
    limite._envios_correo.clear()
    yield
    limite._fallos.clear()
    limite._envios_correo.clear()


@pytest.fixture(autouse=True)
def sin_copias_automaticas(monkeypatch, tmp_path):
    # Los tests no deben hacer copias de la base de datos real ni dejar carpetas sueltas.
    monkeypatch.setattr(config, "BACKUP_HOURS", 0)
    monkeypatch.setattr(config, "BACKUP_DIR", str(tmp_path / "copias"))


@pytest.fixture()
def engine(monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_READ", True)
    # Base de datos en memoria, nueva para cada test.
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    monkeypatch.setattr(db, "engine", eng)
    db.init_db(eng)
    with Session(eng) as s:
        seed(s)
    return eng


@pytest.fixture()
def client(engine):
    app = create_api()

    def _session():
        with Session(engine) as s:
            yield s

    app.dependency_overrides[db.get_session] = _session
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth(client):
    r = client.post("/api/auth/login", json={"username": "tecnico", "password": "tecnico123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
