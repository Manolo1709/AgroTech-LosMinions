# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Límite de intentos de inicio de sesión fallidos."""

from backend import limite


def _login(client, clave, ip=None):
    cab = {"X-Real-IP": ip} if ip else {}
    return client.post("/api/auth/login", json={"username": "admin", "password": clave}, headers=cab)


def test_bloquea_tras_cinco_fallos(client):
    for _ in range(limite.MAX_FALLOS):
        assert _login(client, "mal").status_code == 401
    r = _login(client, "mal")
    assert r.status_code == 429
    assert "Retry-After" in r.headers
    # Ni con la contraseña buena mientras dura el bloqueo
    assert _login(client, "admin123").status_code == 429


def test_un_acierto_borra_los_fallos(client):
    for _ in range(limite.MAX_FALLOS - 1):
        _login(client, "mal")
    assert _login(client, "admin123").status_code == 200
    for _ in range(limite.MAX_FALLOS - 1):
        assert _login(client, "mal").status_code == 401


def test_ip_real():
    # Por detrás del proxy (conexión local) se usa la cabecera que pone nginx
    assert limite.ip_real("127.0.0.1", {"x-real-ip": "203.0.113.7"}) == "203.0.113.7"
    # Si alguien llega directo, la cabecera no cuenta: se la podría inventar
    assert limite.ip_real("198.51.100.4", {"x-real-ip": "203.0.113.7"}) == "198.51.100.4"
    assert limite.ip_real("127.0.0.1", {}) == "127.0.0.1"
