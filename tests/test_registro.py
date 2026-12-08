import pytest
from sqlmodel import Session

from backend import config
from backend.models import User

CLAVE = "una-clave-larga-1"


def _registrar(client, **datos):
    cuerpo = {"name": "Ana García", "email": "ana@example.com", "password": CLAVE, **datos}
    return client.post("/api/auth/register", json=cuerpo)


def test_registro_crea_una_cuenta_que_puede_entrar_y_crear_su_explotacion(client):
    respuesta = _registrar(client)
    assert respuesta.status_code == 201, respuesta.text
    datos = respuesta.json()
    assert datos["username"] == "ana.garcia" and datos["role"] == "agricultor"
    cabeceras = {"Authorization": "Bearer " + datos["access_token"]}
    assert client.get("/api/parcels", headers=cabeceras).json() == []
    assert client.post("/api/holdings", headers=cabeceras, json={"name": "Mi finca"}).status_code == 201
    entrada = client.post("/api/auth/login", json={"username": "ana.garcia", "password": CLAVE})
    assert entrada.status_code == 200 and entrada.json()["role"] == "agricultor"


def test_el_usuario_no_se_repite_ni_lleva_tildes(client):
    assert _registrar(client).json()["username"] == "ana.garcia"
    assert _registrar(client, email="otra@example.com").json()["username"] == "ana.garcia2"
    assert _registrar(client, name="  Ñandú Ç  ", email="nandu@example.com").json()["username"] == "nandu.c"
    assert _registrar(client, name="!!", email="raro@example.com").json()["username"] == "usuario"


def test_el_correo_no_se_puede_repetir(client, engine):
    assert _registrar(client).status_code == 201
    assert _registrar(client, name="Otra", email="ANA@Example.com").status_code == 409
    with Session(engine) as session:
        session.add(User(username="con-google", password_hash="x", role="agricultor", email_google="g@example.com"))
        session.commit()
    assert _registrar(client, name="Tercera", email="g@example.com").status_code == 409


@pytest.mark.parametrize("cambio", [
    {"password": "corta"},
    {"password": "tecnico123"},
    {"password": "x" * 73},
    {"email": "sin-arroba"},
    {"name": "   "},
])
def test_datos_no_validos_se_rechazan(client, cambio):
    assert _registrar(client, **cambio).status_code == 422


def test_registro_apagado_y_tope_de_usuarios(client, monkeypatch):
    monkeypatch.setattr(config, "REGISTRO", False)
    assert _registrar(client).status_code == 404
    monkeypatch.setattr(config, "REGISTRO", True)
    monkeypatch.setattr(config, "REGISTRO_MAX", 1)
    assert _registrar(client).status_code == 403


def test_limite_de_cuentas_nuevas_por_ip(client):
    for numero in range(5):
        assert _registrar(client, email=f"n{numero}@example.com").status_code == 201
    bloqueado = _registrar(client, email="n6@example.com")
    assert bloqueado.status_code == 429 and "Retry-After" in bloqueado.headers
